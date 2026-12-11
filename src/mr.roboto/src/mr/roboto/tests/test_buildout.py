from git import Repo
from git.exc import GitCommandError
from mr.roboto import main
from mr.roboto.buildout import PloneCoreBuildout
from mr.roboto.tests import default_settings
from tempfile import mkdtemp
from webtest import TestApp as BaseApp

import os
import pickle
import pytest
import shutil
import unittest


git_source = "https://github.com/plone/Products"
ssh_source = "git@github.com:plone/Products"
SOURCES = f"""
[buildout]

[sources]
Products.CMFPlone = git {git_source}.CMFPlone.git pushurl={ssh_source}.CMFPlone.git branch=master
Products.CMFCore = git {git_source}.CMFCore.git pushurl={ssh_source}.CMFCore.git branch=2.2.x
Products.CMFDiff = git {git_source}.CMFDiff.git
"""

CHECKOUTS = """
[buildout]
auto-checkout =
    plone.app.contenttypes
    Products.CMFPlone
"""


class BuildoutTest(unittest.TestCase):
    def setUp(self):
        self.coredev_repo = Repo.init(mkdtemp())
        PloneCoreBuildout.PLONE_COREDEV_LOCATION = (
            f"file://{self.coredev_repo.working_tree_dir}"
        )

        self._commit(SOURCES, filename="sources.cfg")
        self._commit(CHECKOUTS, filename="checkouts.cfg")

        app = main({}, **default_settings(parsed=False))
        self.roboto = BaseApp(app)
        self.settings = app.registry.settings

        for plone in self.settings["plone_versions"]:
            self.coredev_repo.create_head(plone)

    def tearDown(self):
        shutil.rmtree(self.coredev_repo.working_tree_dir)
        os.remove(self.settings["sources_file"])
        os.remove(self.settings["checkouts_file"])

    def _commit(self, content="", filename="dummy"):
        dummy_file = os.path.join(self.coredev_repo.working_tree_dir, filename)
        with open(dummy_file, "w") as a_file:
            a_file.write(content)
        self.coredev_repo.index.add([dummy_file])
        self.coredev_repo.index.commit("Random commit")

    def test_get_sources_and_checkouts(self):
        self.roboto.get(
            f'/update-sources-and-checkouts?token={self.settings["api_key"]}'
        )

        with open(self.settings["sources_file"], "br") as sources:
            data = pickle.load(sources)

        self.assertEqual(data[("plone/Products.CMFPlone", "master")], ["5.2", "6.0"])
        self.assertEqual(data[("plone/Products.CMFCore", "2.2.x")], ["5.2", "6.0"])

        with open(self.settings["checkouts_file"], "br") as checkouts:
            data = pickle.load(checkouts)

        self.assertEqual(data["5.2"], ["plone.app.contenttypes", "Products.CMFPlone"])
        self.assertEqual(data["6.0"], ["plone.app.contenttypes", "Products.CMFPlone"])


def test_push_changes_raises_when_rejected(tmp_path, monkeypatch):
    """A rejected push must raise, so the caller can try again."""
    remote = Repo.init(tmp_path / "remote.git", bare=True, initial_branch="6.2")
    seed = Repo.init(tmp_path / "seed", initial_branch="6.2")
    (tmp_path / "seed" / "checkouts.cfg").write_text(CHECKOUTS)
    seed.index.add(["checkouts.cfg"])
    seed.index.commit("Initial commit")
    seed.create_remote("origin", f"file://{remote.git_dir}").push("6.2")
    monkeypatch.setattr(
        PloneCoreBuildout, "PLONE_COREDEV_LOCATION", f"file://{remote.git_dir}"
    )

    buildout = PloneCoreBuildout("6.2")
    try:
        # Meanwhile someone else pushes to the same branch.
        (tmp_path / "seed" / "last_commit.txt").write_text("fake commit")
        seed.index.add(["last_commit.txt"])
        seed.index.commit("[fc] Repository: plone.uuid")
        seed.remote().push("6.2")

        checkouts = os.path.join(buildout.location, "checkouts.cfg")
        with open(checkouts, "a") as a_file:
            a_file.write("    plone.uuid\n")
        buildout.commit_changes(message="Add plone.uuid to checkouts")
        with pytest.raises(GitCommandError):
            buildout.push_changes()
    finally:
        buildout.cleanup()
