from hpthub.registry import load_system_rules


def assigned_system(name, state):
    key = f"{name} {state}"

    for pattern, domains, system in load_system_rules():
        if pattern.search(key):
            return system

    return ""


def test_jackson_hospital():
    assert assigned_system("Jackson Hospital", "AL") == "Jackson Hospital"
    assert assigned_system("Jackson Hospital", "FL") != "Jackson Hospital"


def test_highland_hospital():
    assert assigned_system("Highland Hospital", "CA") == "Alameda Health System"
    assert assigned_system("Highland Hospital", "NY") != "Alameda Health System"
    assert assigned_system("Highland Hospital", "WV") != "Alameda Health System"


def test_marion_general():
    assert assigned_system("Marion General Hospital", "OH") == "OhioHealth"
    assert assigned_system("Marion General Hospital", "IN") != "OhioHealth"
    assert assigned_system("Marion General Hospital", "MS") != "OhioHealth"


def test_wilson_medical():
    assert assigned_system("Wilson Medical Center", "NC") == "Wilson Medical"
    assert assigned_system("Wilson Medical Center", "KS") != "Wilson Medical"


def test_jefferson_state_code_is_case_sensitive():
    # LA/AR carve out two regional "Jefferson" hospitals that are not part
    # of Jefferson Health; a stray lowercase "la" should not trigger that
    # carve-out the same way.
    assert assigned_system("Jefferson Hospital", "LA") != "Jefferson Health"
    assert assigned_system("Jefferson Hospital", "la") == "Jefferson Health"
    assert assigned_system("Jefferson Hospital", "PA") == "Jefferson Health"
