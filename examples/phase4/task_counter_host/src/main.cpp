#include <slint-interpreter.h>
#include <slint.h>

#include <algorithm>
#include <array>
#include <cerrno>
#include <charconv>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <fcntl.h>
#include <iostream>
#include <map>
#include <optional>
#include <spawn.h>
#include <signal.h>
#include <span>
#include <stdexcept>
#include <string>
#include <string_view>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>
#include <utility>
#include <variant>
#include <vector>

extern char **environ;

namespace {

struct Json {
    using Object = std::map<std::string, Json>;
    using Array = std::vector<Json>;
    using Data = std::variant<std::nullptr_t, bool, double, std::string, Object, Array>;
    Data data;
};

class JsonParser {
public:
    explicit JsonParser(std::string_view input) : input_(input) {}

    Json parse() {
        Json value = parse_value();
        skip_space();
        if (position_ != input_.size()) {
            fail("trailing data");
        }
        return value;
    }

private:
    [[noreturn]] void fail(const char *message) const {
        throw std::runtime_error(std::string("invalid worker JSON: ") + message);
    }

    void skip_space() {
        while (position_ < input_.size() &&
               (input_[position_] == ' ' || input_[position_] == '\t' ||
                input_[position_] == '\r' || input_[position_] == '\n')) {
            ++position_;
        }
    }

    bool consume(char expected) {
        skip_space();
        if (position_ < input_.size() && input_[position_] == expected) {
            ++position_;
            return true;
        }
        return false;
    }

    void expect(char expected) {
        if (!consume(expected)) {
            fail("unexpected token");
        }
    }

    static void append_utf8(std::string &out, std::uint32_t codepoint) {
        if (codepoint <= 0x7f) {
            out.push_back(static_cast<char>(codepoint));
        } else if (codepoint <= 0x7ff) {
            out.push_back(static_cast<char>(0xc0 | (codepoint >> 6)));
            out.push_back(static_cast<char>(0x80 | (codepoint & 0x3f)));
        } else if (codepoint <= 0xffff) {
            out.push_back(static_cast<char>(0xe0 | (codepoint >> 12)));
            out.push_back(static_cast<char>(0x80 | ((codepoint >> 6) & 0x3f)));
            out.push_back(static_cast<char>(0x80 | (codepoint & 0x3f)));
        } else if (codepoint <= 0x10ffff) {
            out.push_back(static_cast<char>(0xf0 | (codepoint >> 18)));
            out.push_back(static_cast<char>(0x80 | ((codepoint >> 12) & 0x3f)));
            out.push_back(static_cast<char>(0x80 | ((codepoint >> 6) & 0x3f)));
            out.push_back(static_cast<char>(0x80 | (codepoint & 0x3f)));
        } else {
            throw std::runtime_error("invalid Unicode code point in worker JSON");
        }
    }

    std::uint32_t parse_hex4() {
        if (input_.size() - position_ < 4) {
            fail("short Unicode escape");
        }
        std::uint32_t value = 0;
        for (int i = 0; i < 4; ++i) {
            const char ch = input_[position_++];
            value <<= 4;
            if (ch >= '0' && ch <= '9') {
                value |= static_cast<std::uint32_t>(ch - '0');
            } else if (ch >= 'a' && ch <= 'f') {
                value |= static_cast<std::uint32_t>(ch - 'a' + 10);
            } else if (ch >= 'A' && ch <= 'F') {
                value |= static_cast<std::uint32_t>(ch - 'A' + 10);
            } else {
                fail("invalid Unicode escape");
            }
        }
        return value;
    }

    std::string parse_string() {
        expect('"');
        std::string value;
        while (position_ < input_.size()) {
            const unsigned char ch = static_cast<unsigned char>(input_[position_++]);
            if (ch == '"') {
                return value;
            }
            if (ch < 0x20) {
                fail("control byte in string");
            }
            if (ch != '\\') {
                value.push_back(static_cast<char>(ch));
                continue;
            }
            if (position_ == input_.size()) {
                fail("unfinished string escape");
            }
            const char escaped = input_[position_++];
            switch (escaped) {
            case '"': value.push_back('"'); break;
            case '\\': value.push_back('\\'); break;
            case '/': value.push_back('/'); break;
            case 'b': value.push_back('\b'); break;
            case 'f': value.push_back('\f'); break;
            case 'n': value.push_back('\n'); break;
            case 'r': value.push_back('\r'); break;
            case 't': value.push_back('\t'); break;
            case 'u': {
                std::uint32_t codepoint = parse_hex4();
                if (codepoint >= 0xd800 && codepoint <= 0xdbff) {
                    if (input_.size() - position_ < 6 ||
                        input_[position_] != '\\' || input_[position_ + 1] != 'u') {
                        fail("unpaired high surrogate");
                    }
                    position_ += 2;
                    const std::uint32_t low = parse_hex4();
                    if (low < 0xdc00 || low > 0xdfff) {
                        fail("invalid low surrogate");
                    }
                    codepoint = 0x10000 + ((codepoint - 0xd800) << 10) + (low - 0xdc00);
                } else if (codepoint >= 0xdc00 && codepoint <= 0xdfff) {
                    fail("unpaired low surrogate");
                }
                append_utf8(value, codepoint);
                break;
            }
            default: fail("invalid string escape");
            }
        }
        fail("unterminated string");
    }

    Json parse_number() {
        const std::size_t start = position_;
        if (position_ < input_.size() && input_[position_] == '-') {
            ++position_;
        }
        if (position_ == input_.size() || input_[position_] < '0' || input_[position_] > '9') {
            fail("invalid number");
        }
        if (input_[position_] == '0') {
            ++position_;
        } else {
            while (position_ < input_.size() && input_[position_] >= '0' && input_[position_] <= '9') {
                ++position_;
            }
        }
        if (position_ < input_.size() && input_[position_] == '.') {
            ++position_;
            const std::size_t fraction = position_;
            while (position_ < input_.size() && input_[position_] >= '0' && input_[position_] <= '9') {
                ++position_;
            }
            if (fraction == position_) {
                fail("invalid number fraction");
            }
        }
        if (position_ < input_.size() && (input_[position_] == 'e' || input_[position_] == 'E')) {
            ++position_;
            if (position_ < input_.size() && (input_[position_] == '+' || input_[position_] == '-')) {
                ++position_;
            }
            const std::size_t exponent = position_;
            while (position_ < input_.size() && input_[position_] >= '0' && input_[position_] <= '9') {
                ++position_;
            }
            if (exponent == position_) {
                fail("invalid number exponent");
            }
        }
        std::string token(input_.substr(start, position_ - start));
        char *end = nullptr;
        const double value = std::strtod(token.c_str(), &end);
        if (end != token.c_str() + token.size() || !std::isfinite(value)) {
            fail("number out of range");
        }
        return Json{value};
    }

    Json parse_value() {
        skip_space();
        if (position_ == input_.size()) {
            fail("unexpected end");
        }
        const char ch = input_[position_];
        if (ch == '"') {
            return Json{parse_string()};
        }
        if (ch == '{') {
            ++position_;
            Json::Object object;
            if (consume('}')) {
                return Json{std::move(object)};
            }
            do {
                skip_space();
                if (position_ == input_.size() || input_[position_] != '"') {
                    fail("object key is not a string");
                }
                std::string key = parse_string();
                expect(':');
                if (!object.emplace(std::move(key), parse_value()).second) {
                    fail("duplicate object key");
                }
            } while (consume(','));
            expect('}');
            return Json{std::move(object)};
        }
        if (ch == '[') {
            ++position_;
            Json::Array array;
            if (consume(']')) {
                return Json{std::move(array)};
            }
            do {
                array.push_back(parse_value());
            } while (consume(','));
            expect(']');
            return Json{std::move(array)};
        }
        if (input_.substr(position_, 4) == "true") {
            position_ += 4;
            return Json{true};
        }
        if (input_.substr(position_, 5) == "false") {
            position_ += 5;
            return Json{false};
        }
        if (input_.substr(position_, 4) == "null") {
            position_ += 4;
            return Json{nullptr};
        }
        if (ch == '-' || (ch >= '0' && ch <= '9')) {
            return parse_number();
        }
        fail("unknown value");
    }

    std::string_view input_;
    std::size_t position_ = 0;
};

Json field(const Json::Object &object, const std::string &name) {
    auto it = object.find(name);
    if (it == object.end()) {
        throw std::runtime_error("worker response is missing field: " + name);
    }
    return it->second;
}

std::int64_t integer(const Json &value, const std::string &name) {
    const auto *number = std::get_if<double>(&value.data);
    const double limit = std::ldexp(1.0, 53);
    if (!number || std::trunc(*number) != *number || *number < -limit || *number >= limit) {
        throw std::runtime_error("worker field is not an integer: " + name);
    }
    return static_cast<std::int64_t>(*number);
}

struct State {
    std::int64_t total;
    std::int64_t done;
    std::int64_t remaining;
    std::string summary;
};

struct Response {
    std::int64_t id;
    std::optional<State> state;
    std::optional<std::string> error;
};

Response parse_response(std::string_view line) {
    Json parsed = JsonParser(line).parse();
    const auto *object = std::get_if<Json::Object>(&parsed.data);
    if (!object) {
        throw std::runtime_error("worker response is not an object");
    }
    const std::int64_t id = integer(field(*object, "id"), "id");
    if (id <= 0) {
        throw std::runtime_error("worker response id must be positive");
    }
    const Json &error_value = field(*object, "error");
    std::optional<std::string> error;
    if (const auto *error_text = std::get_if<std::string>(&error_value.data)) {
        error = *error_text;
    } else if (!std::holds_alternative<std::nullptr_t>(error_value.data)) {
        throw std::runtime_error("worker response error must be a string or null");
    }

    const Json &state_value = field(*object, "state");
    std::optional<State> state;
    if (const auto *state_object = std::get_if<Json::Object>(&state_value.data)) {
        const Json summary_value = field(*state_object, "summary");
        const auto *summary = std::get_if<std::string>(&summary_value.data);
        if (!summary) {
            throw std::runtime_error("worker summary is not a string");
        }
        state = State{
            integer(field(*state_object, "total"), "total"),
            integer(field(*state_object, "done"), "done"),
            integer(field(*state_object, "remaining"), "remaining"),
            *summary,
        };
        if (state->total < 0 || state->done < 0 || state->done > state->total ||
            state->remaining != state->total - state->done) {
            throw std::runtime_error("worker state violates counter invariants");
        }
    } else if (!std::holds_alternative<std::nullptr_t>(state_value.data)) {
        throw std::runtime_error("worker response state must be an object or null");
    }
    if (error && state) {
        throw std::runtime_error("worker error response unexpectedly contains state");
    }
    if (!error && !state) {
        throw std::runtime_error("worker success response has no state");
    }
    return Response{id, std::move(state), std::move(error)};
}

std::string json_string(std::string_view value) {
    std::string out = "\"";
    for (unsigned char ch : value) {
        switch (ch) {
        case '"': out += "\\\""; break;
        case '\\': out += "\\\\"; break;
        case '\b': out += "\\b"; break;
        case '\f': out += "\\f"; break;
        case '\n': out += "\\n"; break;
        case '\r': out += "\\r"; break;
        case '\t': out += "\\t"; break;
        default:
            if (ch < 0x20) {
                constexpr char hex[] = "0123456789abcdef";
                out += "\\u00";
                out.push_back(hex[ch >> 4]);
                out.push_back(hex[ch & 0xf]);
            } else {
                out.push_back(static_cast<char>(ch));
            }
        }
    }
    out.push_back('"');
    return out;
}

struct ChildStatus {
    bool exited = false;
    int status = 0;
};

class Worker {
public:
    explicit Worker(const std::string &path) {
        int to_child[2] = {-1, -1};
        int from_child[2] = {-1, -1};
        if (pipe2(to_child, O_CLOEXEC) != 0 || pipe2(from_child, O_CLOEXEC) != 0) {
            const int error = errno;
            close_pair(to_child);
            close_pair(from_child);
            throw std::runtime_error("failed to create worker pipes: " + std::string(std::strerror(error)));
        }
        posix_spawn_file_actions_t actions;
        int result = posix_spawn_file_actions_init(&actions);
        if (result != 0) {
            close_pair(to_child);
            close_pair(from_child);
            throw std::runtime_error("failed to initialize worker process: " +
                                     std::string(std::strerror(result)));
        }
        if (result == 0) result = posix_spawn_file_actions_adddup2(&actions, to_child[0], STDIN_FILENO);
        if (result == 0) result = posix_spawn_file_actions_adddup2(&actions, from_child[1], STDOUT_FILENO);
        if (result == 0) result = posix_spawn_file_actions_addclose(&actions, to_child[0]);
        if (result == 0) result = posix_spawn_file_actions_addclose(&actions, to_child[1]);
        if (result == 0) result = posix_spawn_file_actions_addclose(&actions, from_child[0]);
        if (result == 0) result = posix_spawn_file_actions_addclose(&actions, from_child[1]);
        if (result != 0) {
            posix_spawn_file_actions_destroy(&actions);
            close_pair(to_child);
            close_pair(from_child);
            throw std::runtime_error("failed to configure worker process: " + std::string(std::strerror(result)));
        }
        char *const argv[] = {const_cast<char *>(path.c_str()), nullptr};
        result = posix_spawn(&pid_, path.c_str(), &actions, nullptr, argv, environ);
        posix_spawn_file_actions_destroy(&actions);
        close(to_child[0]);
        close(from_child[1]);
        if (result != 0) {
            close(to_child[1]);
            close(from_child[0]);
            throw std::runtime_error("failed to start FlowCode worker " + path + ": " +
                                     std::strerror(result));
        }
        input_ = to_child[1];
        output_ = from_child[0];
        try {
            set_nonblocking(input_);
            set_nonblocking(output_);
        } catch (...) {
            close_fd(input_);
            close_fd(output_);
            kill(pid_, SIGKILL);
            int status = 0;
            while (waitpid(pid_, &status, 0) < 0 && errno == EINTR) {}
            throw;
        }
    }

    Worker(const Worker &) = delete;
    Worker &operator=(const Worker &) = delete;

    ~Worker() {
        close_fd(input_);
        close_fd(output_);
        if (pid_ > 0 && !child_status_.exited) {
            kill(pid_, SIGKILL);
            int status = 0;
            while (waitpid(pid_, &status, 0) < 0 && errno == EINTR) {}
        }
    }

    std::int64_t send(std::string_view event) {
        if (child_status_.exited || input_ < 0) {
            throw std::runtime_error("worker is not running");
        }
        if (in_flight_.size() >= 32) {
            throw std::runtime_error("too many outstanding worker requests");
        }
        if (next_id_ > 9007199254740991) {
            throw std::runtime_error("worker request id exceeds the safe JSON integer range");
        }
        const std::int64_t id = next_id_++;
        outbound_ += "{\"id\":" + std::to_string(id) + ",\"event\":" +
                     json_string(event) + ",\"payload\":{}}\n";
        in_flight_.push_back(id);
        return id;
    }

    void poll() {
        if (!child_status_.exited) {
            flush_requests();
        }
        read_responses();
        reap_child();
    }

    bool has_response() const { return !responses_.empty(); }

    Response take_response() {
        if (responses_.empty()) {
            throw std::runtime_error("no worker response is available");
        }
        Response response = std::move(responses_.front());
        responses_.pop_front();
        return response;
    }

    bool exited() const { return child_status_.exited; }

    bool exited_successfully() const {
        return child_status_.exited && WIFEXITED(child_status_.status) &&
               WEXITSTATUS(child_status_.status) == 0;
    }

    std::string exit_description() const {
        if (!child_status_.exited) return "worker is still running";
        if (WIFEXITED(child_status_.status)) {
            return "worker exited with status " + std::to_string(WEXITSTATUS(child_status_.status));
        }
        if (WIFSIGNALED(child_status_.status)) {
            return "worker was terminated by signal " + std::to_string(WTERMSIG(child_status_.status));
        }
        return "worker exited unexpectedly";
    }

    void terminate() {
        if (pid_ > 0 && !child_status_.exited) {
            if (kill(pid_, SIGKILL) != 0 && errno != ESRCH) {
                throw std::runtime_error("failed to terminate worker: " +
                                         std::string(std::strerror(errno)));
            }
            int status = 0;
            while (waitpid(pid_, &status, 0) < 0) {
                if (errno != EINTR) {
                    throw std::runtime_error("failed to reap worker: " +
                                             std::string(std::strerror(errno)));
                }
            }
            child_status_ = {true, status};
        }
    }

private:
    static void close_pair(int pair[2]) {
        close_fd(pair[0]);
        close_fd(pair[1]);
    }

    static void close_fd(int &fd) {
        if (fd >= 0) {
            close(fd);
            fd = -1;
        }
    }

    static void set_nonblocking(int fd) {
        const int flags = fcntl(fd, F_GETFL);
        if (flags < 0 || fcntl(fd, F_SETFL, flags | O_NONBLOCK) < 0) {
            throw std::runtime_error("failed to configure worker pipe: " +
                                     std::string(std::strerror(errno)));
        }
    }

    void flush_requests() {
        while (outbound_offset_ < outbound_.size()) {
            const ssize_t written = write(input_, outbound_.data() + outbound_offset_,
                                          outbound_.size() - outbound_offset_);
            if (written > 0) {
                outbound_offset_ += static_cast<std::size_t>(written);
                continue;
            }
            if (written < 0 && errno == EINTR) continue;
            if (written < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) return;
            throw std::runtime_error("failed writing to FlowCode worker: " +
                                     std::string(std::strerror(errno)));
        }
        outbound_.clear();
        outbound_offset_ = 0;
    }

    void read_responses() {
        if (output_ < 0) return;
        std::array<char, 4096> buffer{};
        for (;;) {
            const ssize_t count = read(output_, buffer.data(), buffer.size());
            if (count > 0) {
                inbound_.append(buffer.data(), static_cast<std::size_t>(count));
                if (inbound_.size() > 65536) {
                    throw std::runtime_error("worker response exceeds 64 KiB");
                }
                std::size_t newline;
                while ((newline = inbound_.find('\n')) != std::string::npos) {
                    std::string line = inbound_.substr(0, newline);
                    inbound_.erase(0, newline + 1);
                    Response response = parse_response(line);
                    if (in_flight_.empty() || in_flight_.front() != response.id) {
                        throw std::runtime_error("worker response id did not match the outstanding request");
                    }
                    in_flight_.pop_front();
                    responses_.push_back(std::move(response));
                }
                continue;
            }
            if (count == 0) {
                close_fd(output_);
                if (!inbound_.empty()) {
                    throw std::runtime_error("worker closed stdout before completing an NDJSON line");
                }
                return;
            }
            if (errno == EINTR) continue;
            if (errno == EAGAIN || errno == EWOULDBLOCK) return;
            throw std::runtime_error("failed reading FlowCode worker: " +
                                     std::string(std::strerror(errno)));
        }
    }

    void reap_child() {
        if (pid_ <= 0 || child_status_.exited) return;
        int status = 0;
        const pid_t result = waitpid(pid_, &status, WNOHANG);
        if (result == pid_) {
            child_status_ = {true, status};
            close_fd(input_);
            close_fd(output_);
        } else if (result < 0 && errno != EINTR) {
            throw std::runtime_error("failed checking FlowCode worker: " +
                                     std::string(std::strerror(errno)));
        }
    }

    pid_t pid_ = -1;
    int input_ = -1;
    int output_ = -1;
    std::int64_t next_id_ = 1;
    std::string outbound_;
    std::size_t outbound_offset_ = 0;
    std::string inbound_;
    std::deque<std::int64_t> in_flight_;
    std::deque<Response> responses_;
    ChildStatus child_status_;
};

void require(bool condition, const char *message) {
    if (!condition) {
        throw std::runtime_error(message);
    }
}

void ipc_smoke(const std::string &worker_path) {
    Worker worker(worker_path);
    worker.send("init");
    worker.send("add_task");
    worker.send("add_task");
    worker.send("complete_task");
    worker.send("shutdown");

    const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(2);
    std::vector<Response> responses;
    while (responses.size() < 5 && std::chrono::steady_clock::now() < deadline) {
        worker.poll();
        while (worker.has_response()) responses.push_back(worker.take_response());
        usleep(1000);
    }
    require(responses.size() == 5, "worker did not answer all smoke-test requests");
    require(responses[0].state && responses[0].state->total == 0, "init response mismatch");
    require(responses[3].state && responses[3].state->total == 2 &&
            responses[3].state->done == 1 && responses[3].state->remaining == 1,
            "task-counter response mismatch");
    require(responses[4].state && !responses[4].error, "shutdown response mismatch");

    const auto exit_deadline = std::chrono::steady_clock::now() + std::chrono::seconds(2);
    while (!worker.exited() && std::chrono::steady_clock::now() < exit_deadline) {
        worker.poll();
        usleep(1000);
    }
    require(worker.exited_successfully(), "worker did not exit cleanly after shutdown");
    std::cout << "SLINT_HOST_IPC_SMOKE=PASS responses=" << responses.size()
              << " summary=" << responses[3].state->summary << '\n';
}

void set_state(const slint::ComponentHandle<slint::interpreter::ComponentInstance> &window,
               const State &state) {
    require(window->set_property("total", slint::interpreter::Value(static_cast<double>(state.total))),
            "Slint UI is missing compatible 'total' property");
    require(window->set_property("done", slint::interpreter::Value(static_cast<double>(state.done))),
            "Slint UI is missing compatible 'done' property");
    require(window->set_property("summary", slint::interpreter::Value(slint::SharedString(state.summary))),
            "Slint UI is missing compatible 'summary' property");
}

void set_error(
    const slint::ComponentHandle<slint::interpreter::ComponentInstance> &window,
    std::string_view error) {
    if (!window->set_property("error",
                              slint::interpreter::Value(slint::SharedString(error)))) {
        throw std::runtime_error("Slint UI is missing compatible 'error' property");
    }
}

void ui_smoke(const std::string &worker_path, const std::string &ui_path) {
    Worker worker(worker_path);
    slint::interpreter::ComponentCompiler compiler;
    auto definition = compiler.build_from_path(ui_path);
    if (!definition) {
        for (const auto &diagnostic : compiler.diagnostics()) {
            std::cerr << diagnostic.source_file << ':' << diagnostic.line << ':'
                      << diagnostic.column << ": " << diagnostic.message << '\n';
        }
        throw std::runtime_error("failed to compile Slint UI: " + ui_path);
    }
    auto window = definition->create();
    std::optional<std::string> callback_error;
    for (const auto &[name, event] : {
             std::pair{"add_task", "add_task"},
             std::pair{"complete_task", "complete_task"},
             std::pair{"close_app", "shutdown"}}) {
        const bool installed = window->set_callback(name, [&worker, &callback_error, event](auto) {
            try {
                worker.send(event);
            } catch (const std::exception &error) {
                callback_error = error.what();
            }
            return slint::interpreter::Value{};
        });
        require(installed, (std::string("Slint UI is missing callback '") + name + "'").c_str());
    }
    for (const char *name : {"total", "done", "summary", "error"}) {
        require(window->get_property(name).has_value(),
                (std::string("Slint UI is missing property '") + name + "'").c_str());
    }
    set_error(window, "");

    worker.send("init");
    auto &window_handle = window->window();
    const auto click_button = [&](float x, float y) {
        const slint::LogicalPosition position{slint::Point<float>{x, y}};
        window_handle.dispatch_pointer_move_event(position);
        window_handle.dispatch_pointer_press_event(
                position, slint::PointerEventButton::Left);
        window_handle.dispatch_pointer_release_event(
                position, slint::PointerEventButton::Left);
    };
    click_button(162, 268);
    click_button(162, 268);
    click_button(338, 268);
    const slint::SharedString escape_key(slint::platform::key_codes::Escape);
    window_handle.dispatch_key_press_event(escape_key);
    window_handle.dispatch_key_release_event(escape_key);

    const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(2);
    std::vector<Response> responses;
    while (responses.size() < 5 && std::chrono::steady_clock::now() < deadline) {
        worker.poll();
        while (worker.has_response()) {
            Response response = worker.take_response();
            if (response.state) set_state(window, *response.state);
            responses.push_back(std::move(response));
        }
        usleep(1000);
    }
    require(!callback_error, callback_error ? callback_error->c_str() : "UI callback failed");
    require(responses.size() == 5, "Slint UI did not receive all worker responses");
    require(responses[3].state && responses[3].state->total == 2 &&
            responses[3].state->done == 1 && responses[3].state->remaining == 1,
            "Slint UI callback state mismatch");
    require(responses[4].state && !responses[4].error,
            "Slint UI close callback did not receive a successful shutdown response");
    const auto exit_deadline = std::chrono::steady_clock::now() + std::chrono::seconds(2);
    while (!worker.exited() && std::chrono::steady_clock::now() < exit_deadline) {
        worker.poll();
        usleep(1000);
    }
    require(worker.exited_successfully(), "worker did not exit cleanly after Slint UI close callback");
    std::cout << "SLINT_HOST_UI_INPUT_SMOKE=PASS pointer_clicks=3 escape=1 responses="
              << responses.size()
              << " summary=" << responses[3].state->summary << '\n';
}

void launch_ui(const std::string &worker_path, const std::string &ui_path) {
    Worker worker(worker_path);
    slint::interpreter::ComponentCompiler compiler;
    auto definition = compiler.build_from_path(ui_path);
    if (!definition) {
        for (const auto &diagnostic : compiler.diagnostics()) {
            std::cerr << diagnostic.source_file << ':' << diagnostic.line << ':'
                      << diagnostic.column << ": " << diagnostic.message << '\n';
        }
        throw std::runtime_error("failed to compile Slint UI: " + ui_path);
    }
    auto window = definition->create();
    std::optional<std::string> callback_error;
    for (const char *name : {"add_task", "complete_task"}) {
        const std::string event(name);
        const bool installed = window->set_callback(name, [&worker, &callback_error, event](auto) {
            try {
                worker.send(event);
            } catch (const std::exception &error) {
                callback_error = error.what();
            }
            return slint::interpreter::Value{};
        });
        require(installed, (std::string("Slint UI is missing callback '") + name + "'").c_str());
    }

    bool shutting_down = false;
    bool close_requested = false;
    std::optional<std::chrono::steady_clock::time_point> shutdown_deadline;
    const auto request_shutdown = [&]() {
        if (shutting_down) return;
        shutting_down = true;
        close_requested = true;
        shutdown_deadline = std::chrono::steady_clock::now() + std::chrono::seconds(2);
        try {
            worker.send("shutdown");
            set_error(window, "Shutting down...");
        } catch (const std::exception &error) {
            callback_error = error.what();
            slint::quit_event_loop();
        }
    };

    window->window().on_close_requested([&]() {
        request_shutdown();
        return slint::CloseRequestResponse::KeepWindowShown;
    });

    slint::Timer timer;
    timer.start(slint::TimerMode::Repeated, std::chrono::milliseconds(20), [&]() {
        try {
            worker.poll();
            while (worker.has_response()) {
                const Response response = worker.take_response();
                if (response.error && !response.error->empty()) {
                    set_error(window, *response.error);
                    continue;
                }
                if (!response.state) {
                    throw std::runtime_error("worker success response has no state");
                }
                set_error(window, "");
                set_state(window, *response.state);
            }
            if (callback_error) {
                set_error(window, *callback_error);
                callback_error.reset();
            }
            if (worker.exited()) {
                if (!shutting_down || !worker.exited_successfully()) {
                    set_error(window, worker.exit_description());
                    if (!shutting_down) return;
                }
                if (close_requested) {
                    slint::quit_event_loop();
                }
            }
            if (shutdown_deadline && std::chrono::steady_clock::now() >= *shutdown_deadline &&
                !worker.exited()) {
                worker.terminate();
                set_error(window, "worker did not exit gracefully");
                slint::quit_event_loop();
            }
        } catch (const std::exception &error) {
            set_error(window, error.what());
            if (shutting_down) slint::quit_event_loop();
        }
    });

    window->set_callback("close_app", [&](auto) {
        request_shutdown();
        return slint::interpreter::Value{};
    });
    worker.send("init");
    window->run();
    timer.stop();
    if (!worker.exited()) {
        worker.terminate();
    }
    if (callback_error) {
        throw std::runtime_error(*callback_error);
    }
}

} // namespace

int main(int argc, char **argv) {
    try {
        ::signal(SIGPIPE, SIG_IGN);
        if (argc == 3 && std::string_view(argv[1]) == "--ipc-smoke") {
            ipc_smoke(argv[2]);
            return 0;
        }
        if (argc == 4 && std::string_view(argv[1]) == "--ui-smoke") {
            ui_smoke(argv[2], argv[3]);
            return 0;
        }
        if (argc != 3) {
            std::cerr << "usage: flowcode_slint_host <flowcode-worker> <ui.slint>\n"
                         "       flowcode_slint_host --ipc-smoke <flowcode-worker>\n"
                         "       flowcode_slint_host --ui-smoke <flowcode-worker> <ui.slint>\n";
            return 2;
        }
        launch_ui(argv[1], argv[2]);
        return 0;
    } catch (const std::exception &error) {
        std::cerr << "FlowCode Slint host: " << error.what() << '\n';
        return 1;
    }
}
