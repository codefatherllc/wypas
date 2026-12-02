import unittest

from smoke import startup_messages


STARTUP = """Mounted explicit asset root at '/bundle/runtime'
Downloading active appearance release fixture
Activated cached appearance release 'fixture' namespace 12
Using pre-activated appearance release fixture namespace 12
"""


class StartupMessagesTest(unittest.TestCase):
    def test_legacy_rehearsal_accepts_the_existing_four_messages(self):
        self.assertEqual(len(startup_messages(STARTUP, require_runtime_init=False)), 4)

    def test_new_rehearsal_requires_exact_runtime_init_line_after_appearance_activation(self):
        for log in (
            STARTUP,
            STARTUP + "Login screen ready\n",
            STARTUP + "Runtime init finished with errors\n",
            "Runtime init finished\n" + STARTUP,
        ):
            with self.subTest(log=log):
                self.assertIsNone(startup_messages(log, require_runtime_init=True))
        messages = startup_messages(STARTUP + "Runtime init finished\n", require_runtime_init=True)
        self.assertEqual(len(messages), 5)
        self.assertEqual(messages[-1], "Runtime init finished")


if __name__ == "__main__":
    unittest.main()
