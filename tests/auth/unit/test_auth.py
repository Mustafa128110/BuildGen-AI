import unittest

from buildgen_api.config import origin
from buildgen_api.validation import AuthValidationError, validate_credentials, validate_registration

REGISTRATION = {
    "username": "Alex_Studio",
    "fullName": "Alex O'Connor",
    "organization": "Student Studio",
    "email": "  Alex@Example.com ",
    "password": "  Exact Password 42!  ",
    "confirmPassword": "  Exact Password 42!  ",
}


class ConfigTests(unittest.TestCase):
    def test_normalizes_public_origin(self):
        self.assertEqual(origin("https://example.com:443/"), "https://example.com")
        self.assertEqual(origin("http://localhost:3000/"), "http://localhost:3000")

    def test_invalid_origins(self):
        urls = ("ftp://external.example", "https://name:secret@example.com", "https://example.com?query=x",
                "https://example.com#fragment", "https://example.com/other", "not-a-url")
        for url in urls:
            with self.subTest(url=url), self.assertRaises(ValueError):
                origin(url)


class ValidationTests(unittest.TestCase):
    def test_normalizes_labels_without_modifying_password(self):
        result = validate_registration({**REGISTRATION, "fullName": "  Alex   O'Connor  "})
        self.assertEqual(result.email, "alex@example.com")
        self.assertEqual(result.username, "alex_studio")
        self.assertEqual(result.full_name, "Alex O'Connor")
        self.assertEqual(result.password, REGISTRATION["password"])

    def test_rejects_invalid_emails(self):
        for email in ("' OR 1=1 --", "a@example.com' OR '1'='1", "<script>@example.com", "a\n@example.com", "a@", "", "a" * 255 + "@example.com"):
            with self.subTest(email=email), self.assertRaises(ValueError):
                validate_credentials({"email": email, "password": "test"})

    def test_rejects_malformed_fields(self):
        for data in ({}, {"email": 42, "password": "test"}, {"email": "a@example.com", "password": 42},
                     {"email": "a@example.com", "password": "test", "remember": "false"}):
            with self.subTest(data=data), self.assertRaises(ValueError):
                validate_credentials(data)

    def test_signup_requires_length_letters_a_number_and_a_symbol(self):
        for password, text in (
            ("Shortcode8!", "15 characters"),
            ("abc123456789!!!", "8 letters"),
            ("A long phrase!!!", "1 number"),
            ("A long phrase123", "1 special symbol"),
            ("a" * 129, "128 characters"),
        ):
            with self.subTest(password=password), self.assertRaisesRegex(AuthValidationError, text):
                validate_registration({**REGISTRATION, "password": password, "confirmPassword": password})
        for fields in ({"confirmPassword": "different"}, {"password": "hello\0world123"}):
            with self.subTest(fields=fields), self.assertRaises(AuthValidationError):
                validate_registration({**REGISTRATION, **fields})
        password = "a" * 13 + "1!"
        self.assertEqual(validate_registration({**REGISTRATION, "password": password, "confirmPassword": password}).password, password)

    def test_signup_rejects_malformed_email_structure(self):
        for email in ("alex.example.com", "alex@@example.com", ".alex@example.com", "alex..work@example.com",
                      "alex@-example.com", "alex@example", "alex@example.123", "a" * 65 + "@example.com"):
            with self.subTest(email=email), self.assertRaises(AuthValidationError) as error:
                validate_registration({**REGISTRATION, "email": email})
            self.assertEqual(error.exception.field, "email")
        self.assertEqual(validate_registration({**REGISTRATION, "email": "Alex.Work+FYP@dept.example.com"}).email,
                         "alex.work+fyp@dept.example.com")

    def test_signup_rejects_invalid_usernames(self):
        for username in ("ab", "1alex", "alex-doe", "alex doe", "a" * 31):
            with self.subTest(username=username), self.assertRaises(AuthValidationError) as error:
                validate_registration({**REGISTRATION, "username": username})
            self.assertEqual(error.exception.field, "username")

    def test_validates_display_metadata(self):
        self.assertEqual(validate_registration(REGISTRATION).full_name, "Alex O'Connor")
        for name in ("A", "a" * 81, "<script>alert(1)</script>", "A\0B", "A\nB"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                validate_registration({**REGISTRATION, "fullName": name})
        for organization in ("x" * 121, {}, "abc\0def"):
            with self.subTest(organization=organization), self.assertRaises(ValueError):
                validate_registration({**REGISTRATION, "organization": organization})

    def test_accepts_existing_shorter_passwords(self):
        self.assertEqual(validate_credentials({"email": "a@example.com", "password": "short"}).password, "short")
        with self.assertRaises(ValueError):
            validate_credentials({"email": "a@example.com", "password": ""})
        self.assertEqual(validate_credentials({"identifier": " Alex_Studio ", "password": "short"}).identifier, "alex_studio")
