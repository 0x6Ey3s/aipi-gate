import numpy as np
import pytest

from aipigate.people import People


def unit(*values):
    vector = np.zeros(128, np.float32)
    vector[: len(values)] = values
    return vector / np.linalg.norm(vector)


def test_register_reload_identify_and_remove(tmp_path):
    people = People(tmp_path)
    people.add("Sara Alami", np.array([unit(1, 0.1 * i) for i in range(5)]))
    people.add("Élodie", np.array([unit(0, 0, 1)] * 5))
    people = People(tmp_path)  # read again from the disk
    assert people.names == ["Sara Alami", "Élodie"]
    assert people.identify(unit(1), 0.5).name == "Sara Alami"
    assert people.identify(unit(0, 0, 0, 1), 0.5).name is None
    assert people.remove("Élodie") and not people.remove("Élodie")
    assert People(tmp_path).names == ["Sara Alami"]


def test_nobody_registered_means_nobody_recognised(tmp_path):
    assert People(tmp_path).identify(unit(1), 0.5).name is None


def test_same_name_with_other_capitals_replaces(tmp_path):
    people = People(tmp_path)
    people.add("Ali", np.array([unit(1)]))
    people.add("ALI", np.array([unit(0, 1)]))
    assert people.names == ["ALI"] and People(tmp_path).names == ["ALI"]


@pytest.mark.parametrize("name", ["", "../../etc/passwd", "a/b", "x" * 41, "-rf", "a\nb;"])
def test_dangerous_names_are_refused(name):
    with pytest.raises(ValueError):
        People.check_name(name)
