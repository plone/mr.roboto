from pathlib import Path
from mr.roboto.tests import default_settings
from paste.deploy import loadapp
from webtest import TestApp

import tempfile
import unittest


class PackagingTest(unittest.TestCase):
    def test_load_app_from_paste_config(self):
        settings = default_settings(parsed=False)
        config = "[app:main]\nuse = egg:mr.roboto\n"
        config += "\n".join(f"{key} = {value}" for key, value in settings.items())

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.ini"
            path.write_text(config)
            app = loadapp(f"config:{path}")
            response = TestApp(app).get("/", status=200)

        self.assertIn("Welcome to mr.roboto!", response.ubody)
