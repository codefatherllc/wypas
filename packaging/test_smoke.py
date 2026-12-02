import unittest

from smoke import startup_messages


STARTUP = """Mounted explicit asset root at '/bundle/runtime'
Downloading active appearance release fixture
Activated cached appearance release 'fixture' namespace 12
Using pre-activated appearance release fixture namespace 12
"""


class StartupMessagesTest(unittest.TestCase):
    def test_legacy_rehearsal_accepts_the_existing_four_messages(self):
        self.assertEqual(len(startup_messages(STARTUP, require_login=False)), 4)

    def test_new_rehearsal_requires_the_login_module_after_appearance_activation(self):
        self.assertIsNone(startup_messages(STARTUP, require_login=True))
        self.assertIsNone(startup_messages("Login screen ready\n" + STARTUP, require_login=True))
        messages = startup_messages(STARTUP + "Login screen ready\n", require_login=True)
        self.assertEqual(len(messages), 5)
        self.assertEqual(messages[-1], "Login screen ready")


if __name__ == "__main__":
    unittest.main()
