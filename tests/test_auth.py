#Authentication Route Tests

import unittest
from tests.base import FlaskAppTestCase
from extensions import db
from models import User


class AuthRouteTests(FlaskAppTestCase):

    #Registering a new user should create a User row and store the password as a hash
    def test_register_creates_user_with_hashed_password(self):
        response = self.client.post('/auth/register', data={
            'username': 'alice',
            'password': 'super-secret-123',
        }, follow_redirects=True)

        self.assertEqual(response.status_code, 200)

        user = User.query.filter_by(Username='alice').first()
        self.assertIsNotNone(user, 'User should have been created')
        # The stored password must NOT equal the plaintext
        self.assertNotEqual(user.Password, 'super-secret-123',
                            'Password must be hashed before storage')
        # Werkzeug hashes start with a method identifier like "pbkdf2:" or "scrypt:"
        self.assertTrue(':' in user.Password,
                        'Hashed password should contain a method separator')

    #Trying to register with a username that already exists should fail
    def test_register_duplicate_username_rejected(self):
        # Seed a user first
        existing = User(Username='alice')
        existing.set_password('password1')
        db.session.add(existing)
        db.session.commit()

        # Try to register with the same name
        self.client.post('/auth/register', data={
            'username': 'alice',
            'password': 'different-password',
        }, follow_redirects=True)

        # Only ONE user with that name should exist
        count = User.query.filter_by(Username='alice').count()
        self.assertEqual(count, 1, 'Duplicate username should not create a second User')



    #Logging in with the right password should redirect to the homepage and populate the session with the user_id
    def test_login_with_correct_password_succeeds(self):
        self.seed_basic_fixtures()  # Creates 'testuser' / 'correct-password'

        response = self.login('testuser', 'correct-password')
        self.assertEqual(response.status_code, 200)

        # After login, session should contain user_id
        with self.client.session_transaction() as sess:
            self.assertIn('user_id', sess, 'Session should have user_id after login')

    #A wrong password should not establish a session
    def test_login_wrong_password_fails(self):
        self.seed_basic_fixtures()

        response = self.login('testuser', 'wrong-password')
        self.assertEqual(response.status_code, 200)

        with self.client.session_transaction() as sess:
            self.assertNotIn('user_id', sess,
                             'Wrong password must not establish a session')

    #Logging in with a username that doesn't exist should behave the same way as a wrong password 
    def test_login_nonexistent_user_fails(self):
        response = self.login('ghost', 'any-password')
        self.assertEqual(response.status_code, 200)

        with self.client.session_transaction() as sess:
            self.assertNotIn('user_id', sess)

    #After logout, the session should no longer contain user_id
    def test_logout_clears_session(self):
        self.seed_basic_fixtures()
        self.login('testuser', 'correct-password')

        # Confirm logged-in state
        with self.client.session_transaction() as sess:
            self.assertIn('user_id', sess)

        self.logout()

        # After logout, user_id should be gone
        with self.client.session_transaction() as sess:
            self.assertNotIn('user_id', sess, 'Logout should clear the session')


if __name__ == '__main__':
    unittest.main()
