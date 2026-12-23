cmake_minimum_required(VERSION 3.21)
project(flowcode_slint_host LANGUAGES CXX)

find_package(Slint 1.19.1 EXACT CONFIG REQUIRED)

add_executable(flowcode_slint_host src/main.cpp)
target_link_libraries(flowcode_slint_host PRIVATE Slint::Slint)
target_compile_features(flowcode_slint_host PRIVATE cxx_std_20)
target_compile_options(flowcode_slint_host PRIVATE -Wall -Wextra -Wpedantic -Werror)

get_target_property(SLINT_LIBRARY Slint::slint_cpp INTERFACE_LINK_LIBRARIES)
get_target_property(SLINT_LIBRARY_PATH slint_cpp-shared IMPORTED_LOCATION)
get_filename_component(SLINT_LIBRARY_DIR "${SLINT_LIBRARY_PATH}" DIRECTORY)
set_target_properties(flowcode_slint_host PROPERTIES
    BUILD_RPATH "${SLINT_LIBRARY_DIR}"
    INSTALL_RPATH "$ORIGIN/../lib"
)
