import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from update import (
    UploadError,
    UploadFile,
    account_settings,
    available_accounts,
    choose_account,
    collect_files,
    add_random_coauthor,
    get_commit_message,
    git_blob_sha,
    plan_upload,
    upload,
    validate_commit_message,
)


class FakeGitHubApi:
    def __init__(self):
        self.default_branch = "main"
        self.references = {"main": "base-commit"}
        self.commits = {"base-commit": {"tree": {"sha": "base-tree"}}}
        self.trees = {"base-tree": []}
        self.requests = []
        self.next_blob = 0

    def request(self, method, path, payload=None):
        self.requests.append((method, path, payload))
        if method == "GET" and path == "":
            return {"default_branch": self.default_branch}
        if method == "GET" and path.startswith("/git/ref/heads/"):
            branch = path.removeprefix("/git/ref/heads/")
            if branch not in self.references:
                raise UploadError("Not found", status_code=404)
            return {"object": {"sha": self.references[branch]}}
        if method == "GET" and path.startswith("/git/commits/"):
            return self.commits[path.removeprefix("/git/commits/")]
        if method == "GET" and path.startswith("/git/trees/"):
            tree_sha = path.removeprefix("/git/trees/").split("?", 1)[0]
            return {"tree": self.trees[tree_sha], "truncated": False}
        if method == "POST" and path == "/git/blobs":
            self.next_blob += 1
            return {"sha": f"uploaded-blob-{self.next_blob}"}
        if method == "POST" and path == "/git/trees":
            self.last_tree_payload = payload
            return {"sha": "new-tree"}
        if method == "POST" and path == "/git/commits":
            self.last_commit_payload = payload
            return {"sha": "new-commit"}
        if method == "PATCH" and path.startswith("/git/refs/heads/"):
            self.last_ref_payload = payload
            return {}
        if method == "POST" and path == "/git/refs":
            self.last_ref_payload = payload
            return {}
        raise AssertionError(f"Unexpected API request: {method} {path}")


class UploaderTests(unittest.TestCase):
    def make_file(self, directory: Path, name: str, content: bytes) -> UploadFile:
        path = directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return UploadFile(
            path=name,
            local_path=path,
            mode="100644",
            size=len(content),
        )

    def test_account_profiles_are_selected_without_exposing_credentials(self):
        settings = {
            "GITHUB_ACCOUNTS": "owner,contributor",
            "GITHUB_DEFAULT_ACCOUNT": "owner",
            "GITHUB_TOKEN_OWNER": "owner-secret",
            "GITHUB_REPO_URL_OWNER": "https://github.com/acme/project",
            "GITHUB_TOKEN_CONTRIBUTOR": "contributor-secret",
            "GITHUB_REPO_URL_CONTRIBUTOR": "https://github.com/alice/project",
        }

        self.assertEqual(available_accounts(settings), ["owner", "contributor"])
        self.assertEqual(choose_account(settings, None), "owner")
        self.assertEqual(choose_account(settings, "contributor"), "contributor")
        profile = account_settings(settings, "contributor")
        self.assertEqual(
            profile["GITHUB_REPO_URL"], "https://github.com/alice/project"
        )
        self.assertEqual(profile["GITHUB_TOKEN"], "contributor-secret")
        with self.assertRaises(UploadError):
            choose_account(settings, "missing")

    def test_non_default_profile_requires_an_explicit_repository(self):
        settings = {
            "GITHUB_REPO_URL": "https://github.com/acme/project",
            "GITHUB_TOKEN": "owner-secret",
            "GITHUB_TOKEN_CONTRIBUTOR": "contributor-secret",
        }

        with self.assertRaisesRegex(UploadError, "GITHUB_REPO_URL"):
            account_settings(settings, "contributor")

    def test_commit_adds_random_coauthor_trailer_from_configured_emails(self):
        settings = {
            "GITHUB_EMAILS": "one@example.com, two@example.com,not-an-email"
        }

        with patch("update.random.choice", return_value="two@example.com") as choice:
            message, email = add_random_coauthor(
                "fix: repair uploader", settings
            )

        self.assertEqual(email, "two@example.com")
        self.assertEqual(
            message,
            "fix: repair uploader\n\nCo-authored-by: Contributor <two@example.com>",
        )
        choice.assert_called_once_with(["one@example.com", "two@example.com"])

    def test_random_coauthor_requires_valid_email_configuration(self):
        with self.assertRaisesRegex(UploadError, "GITHUB_EMAILS"):
            add_random_coauthor("fix: repair uploader", {"GITHUB_EMAILS": "invalid"})

    def test_commit_messages_must_follow_conventional_commits(self):
        self.assertEqual(
            validate_commit_message("  fix(uploader): skip unchanged files  "),
            "fix(uploader): skip unchanged files",
        )
        self.assertEqual(
            get_commit_message("docs: explain contributor workflow", {}),
            "docs: explain contributor workflow",
        )
        self.assertEqual(
            get_commit_message(
                None,
                {"GITHUB_COMMIT_MESSAGE": "fix: sync changed project files"},
            ),
            "fix: sync changed project files",
        )
        self.assertEqual(
            get_commit_message(
                "docs: per-run override",
                {"GITHUB_COMMIT_MESSAGE": "fix: default from env"},
            ),
            "docs: per-run override",
        )
        with self.assertRaisesRegex(UploadError, "Conventional Commits"):
            get_commit_message("fixed some stuff", {})

    def test_collect_files_never_includes_root_env_secrets(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "update.env").write_text("GITHUB_TOKEN=secret\n")
            (root / "uploader.env").write_text("GITHUB_TOKEN=secret\n")
            (root / "source.txt").write_text("source\n")

            files = collect_files(root, "")

            self.assertEqual([item.path for item in files], ["source.txt"])

    def test_plan_upload_skips_identical_blobs_and_modes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            unchanged = self.make_file(root, "unchanged.txt", b"same")
            changed = self.make_file(root, "changed.txt", b"new")
            api = FakeGitHubApi()
            api.trees["base-tree"] = [
                {
                    "path": "unchanged.txt",
                    "type": "blob",
                    "mode": "100644",
                    "sha": git_blob_sha(b"same"),
                },
                {
                    "path": "changed.txt",
                    "type": "blob",
                    "mode": "100644",
                    "sha": git_blob_sha(b"old"),
                },
            ]

            plan = plan_upload(api, [unchanged, changed], "")

            self.assertEqual([item.path for item, _ in plan.changes], ["changed.txt"])
            self.assertEqual(plan.base_commit, "base-commit")
            self.assertEqual(plan.base_tree, "base-tree")

    def test_upload_preserves_base_tree_and_updates_branch_without_force(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            changed = self.make_file(root, "changed.txt", b"new")
            api = FakeGitHubApi()
            plan = plan_upload(api, [changed], "")

            branch = upload(
                api,
                plan,
                "fix(uploader): sync changed files\n\n"
                "Co-authored-by: Contributor <contributor@example.test>",
                "Alice",
                "alice@example.test",
            )

            blob_posts = [
                request for request in api.requests
                if request[0] == "POST" and request[1] == "/git/blobs"
            ]
            self.assertEqual(len(blob_posts), 1)
            self.assertEqual(api.last_tree_payload["base_tree"], "base-tree")
            self.assertEqual(api.last_commit_payload["parents"], ["base-commit"])
            self.assertEqual(api.last_commit_payload["author"]["name"], "Alice")
            self.assertEqual(
                api.last_commit_payload["author"]["email"], "alice@example.test"
            )
            self.assertEqual(
                api.last_commit_payload["message"],
                "fix(uploader): sync changed files\n\n"
                "Co-authored-by: Contributor <contributor@example.test>",
            )
            self.assertEqual(api.last_ref_payload, {"sha": "new-commit", "force": False})
            self.assertEqual(branch, "main")

    def test_new_branch_is_created_from_default_branch(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            changed = self.make_file(root, "changed.txt", b"new")
            api = FakeGitHubApi()

            plan = plan_upload(api, [changed], "contributor-work")
            upload(api, plan, "Update files", "", "")

            self.assertFalse(plan.reference_exists)
            self.assertEqual(plan.base_commit, "base-commit")
            self.assertEqual(
                api.last_ref_payload,
                {"ref": "refs/heads/contributor-work", "sha": "new-commit"},
            )


if __name__ == "__main__":
    unittest.main()
