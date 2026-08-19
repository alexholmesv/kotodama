"""
Regression coverage for MASTER_PLAN 6.10 — POST /api/profile/update-self must return the
avatar it just saved, not a stale pre-update snapshot.

Bug: the handler built its response from g.current_identity, a row snapshot taken once per
request before the handler's own UPDATE runs, so a freshly-saved avatar was echoed back as
whatever the avatar was *before* this request. Fix: echo the submitted value directly instead.
"""
import pytest

from dotenv import load_dotenv
load_dotenv()


class TestProfileUpdateSelfAvatar:
    def _login_as_owner(self, client, vessel_owner):
        person, identity, temp_pw = vessel_owner
        client.post(
            '/login',
            data={'email': 'owner@testschool.local', 'password': temp_pw},
            headers={'Host': 'testschool.localhost'},
        )

    def test_new_avatar_returned_not_previous(self, client, vessel_owner, provisioned_vessel):
        """First save sets an avatar; a second save to a different value must return the
        NEW value, not the one g.current_identity captured at the start of that request."""
        self._login_as_owner(client, vessel_owner)
        host = {'Host': 'testschool.localhost'}

        first = client.post(
            '/api/profile/update-self',
            json={'first_name': 'Test', 'last_name': 'Owner', 'bio': '', 'avatar': 'char:2'},
            headers=host,
        )
        assert first.status_code == 200
        assert first.get_json()['avatar_url'] == 'char:2'

        second = client.post(
            '/api/profile/update-self',
            json={'first_name': 'Test', 'last_name': 'Owner', 'bio': '', 'avatar': 'char:5'},
            headers=host,
        )
        assert second.status_code == 200
        body = second.get_json()
        assert body['ok'] is True
        # The bug: this used to come back 'char:2' — the value from BEFORE this request's
        # own UPDATE, because g.current_identity is a pre-request snapshot.
        assert body['avatar_url'] == 'char:5'

    def test_avatar_cleared_to_gradient_returns_gradient(self, client, vessel_owner, provisioned_vessel):
        """Switching back to the gradient mode must not echo a leftover char/data avatar."""
        self._login_as_owner(client, vessel_owner)
        host = {'Host': 'testschool.localhost'}

        client.post(
            '/api/profile/update-self',
            json={'first_name': 'Test', 'last_name': 'Owner', 'bio': '', 'avatar': 'char:1'},
            headers=host,
        )
        cleared = client.post(
            '/api/profile/update-self',
            json={'first_name': 'Test', 'last_name': 'Owner', 'bio': '', 'avatar': 'gradient'},
            headers=host,
        )
        assert cleared.status_code == 200
        assert cleared.get_json()['avatar_url'] == 'gradient'
