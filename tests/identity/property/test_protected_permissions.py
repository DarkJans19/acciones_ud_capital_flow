import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from acciones_ud.identity.domain.rbac import protect_permission
from acciones_ud.shared.domain.errors import AppError, ErrorCode


# Feature: admin-mod-07, Property 18: Protección de permisos administrativos
@settings(max_examples=100)
@given(
    st.sampled_from(
        ["investor", "broker", "administrator", "auditor_analyst", "director"]
    ),
    st.one_of(
        st.sampled_from(
            [
                "admin:fees",
                "admin:fees:read",
                "admin:audit",
                "admin:audit:log",
                "admin:compliance:read",
                "admin:bi",
                "admin:rbac",
                "admin:users",
                "admin:users:read",
                "admin:commissions",
                "admin:compliance",
                "market:read",
            ]
        ),
        st.text(min_size=1, max_size=40),
    ),
    st.booleans(),
)
def test_closed_administrative_role_allowlist(role, permission, remove):
    read_allowed = {
        "admin:audit": {"administrator", "auditor_analyst"},
        "admin:audit:log": {"administrator", "auditor_analyst"},
        "admin:compliance": {"administrator", "auditor_analyst"},
        "admin:compliance:read": {"administrator", "auditor_analyst"},
        "admin:bi": {"administrator", "auditor_analyst", "director"},
        "admin:users:read": {"administrator", "auditor_analyst", "director"},
        "admin:fees": {"administrator", "director"},
        "admin:fees:read": {"administrator", "director"},
        "admin:commissions": {"administrator", "director"},
    }
    protected = (
        not remove
        and permission.startswith("admin:")
        and role not in read_allowed.get(permission, {"administrator"})
    ) or (remove and role == "administrator" and permission == "admin:rbac")
    if protected:
        with pytest.raises(AppError) as caught:
            protect_permission(role, permission, remove)
        assert caught.value.code == ErrorCode.PROTECTED_PERMISSION
    else:
        protect_permission(role, permission, remove)
