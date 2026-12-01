"""Who counts as a class's teacher.

A teacher is matched to a class by name: the class's `instructor` equals their full name. The demo owner
(a registered test account that owns the vessel) counts as teacher of every class, so the Teacher view
can be shown with real content without renaming anybody's instructor.
"""
from vessel_engine.test_accounts import is_demo_owner


def teaches(class_row: dict, person: dict, identity: dict | None) -> bool:
    """True when `person`, signed in with `identity`, is the teacher of `class_row`."""
    if is_demo_owner(person, identity):
        return True
    name = (person.get("full_name") or "").strip().lower()
    return (class_row.get("instructor") or "").strip().lower() == name
