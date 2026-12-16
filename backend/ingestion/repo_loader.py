"""Load a public GitHub repository or validate a local source directory."""
from __future__ import annotations

import hashlib
import logging
import shutil
import stat
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import git

from backend.config import REPO_CACHE_DIR

logger = logging.getLogger(__name__)


class RepoLoader:
    def load(
        self,
        repo_url: Optional[str] = None,
        local_path: Optional[str] = None,
        branch: Optional[str] = None,
    ) -> tuple[Path, str]:
        if bool(repo_url) == bool(local_path):
            raise ValueError("Provide exactly one repository URL or local path.")
        if local_path:
            return self._validate_local(local_path)
        return self._clone(repo_url, branch)

    def _clone(self, repo_url: str, branch: Optional[str]) -> tuple[Path, str]:
        url = urlparse(repo_url)
        parts = url.path.strip("/").split("/")
        if url.scheme != "https" or url.netloc.lower() != "github.com" or len(parts) != 2:
            raise ValueError("Use an HTTPS GitHub repository URL.")
        if branch:
            try:
                git.Git().check_ref_format("--branch", branch)
            except git.GitCommandError as error:
                raise ValueError("Invalid Git branch name.") from error

        repo_name = parts[-1].removesuffix(".git")
        cache_key = hashlib.sha256(f"{repo_url.rstrip('/')}|{branch or 'HEAD'}".encode()).hexdigest()[:20]
        cache_root = REPO_CACHE_DIR.resolve()
        cache_root.mkdir(parents=True, exist_ok=True)
        destination = cache_root / cache_key
        try:
            if destination.exists():
                with git.Repo(destination) as repository:
                    if not repository.head.is_valid():
                        raise ValueError(f"The cached checkout is incomplete: {destination}")
                    if repository.is_dirty(untracked_files=True):
                        raise ValueError("The cached repository has local changes. Use a local path to index those changes.")
                    with repository.git.custom_environment(GIT_TERMINAL_PROMPT="0"):
                        repository.git.fetch("origin", branch or "HEAD")
                        repository.git.checkout("--detach", "FETCH_HEAD")
            else:
                # Clone in place. Moving a newly cloned directory can fail on Windows
                # while Git or antivirus software still has a file open.
                options = {"depth": 1, "env": {"GIT_TERMINAL_PROMPT": "0"}}
                if branch:
                    options["branch"] = branch
                try:
                    with git.Repo.clone_from(repo_url, destination, **options):
                        pass
                except Exception:
                    # Only this attempt's newly created checkout may be removed.
                    if (
                        destination.exists()
                        and not destination.is_symlink()
                        and destination.resolve().parent == cache_root
                        and destination.name == cache_key
                    ):
                        try:
                            shutil.rmtree(destination, onerror=self._remove_readonly)
                        except OSError:
                            logger.warning("Could not clean up failed checkout at %s", destination, exc_info=True)
                    raise
        except git.GitCommandError as error:
            logger.exception("Git repository loading failed")
            raise ValueError("Could not load the repository. Check the GitHub URL, branch, network, and access permissions.") from error
        return destination, repo_name

    @staticmethod
    def _remove_readonly(function, path, error_info):
        """Allow cleanup of read-only Git object files created by this clone."""
        Path(path).chmod(stat.S_IREAD | stat.S_IWRITE)
        function(path)

    def _validate_local(self, local_path: str) -> tuple[Path, str]:
        path = Path(local_path).expanduser().resolve()
        if not path.exists():
            raise FileNotFoundError(f"Local path not found: {path}")
        if not path.is_dir():
            raise NotADirectoryError(f"Expected a directory: {path}")
        return path, path.name
