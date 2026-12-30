from dataset import FEATURE_NAMES, generate_dataset


def test_dataset_is_deterministic_and_retains_whole_run_seeds() -> None:
    first = generate_dataset((10, 11), samples_per_run=3)
    second = generate_dataset((10, 11), samples_per_run=3)
    assert first == second
    assert [sample.run_seed for sample in first] == [10, 10, 10, 11, 11, 11]
    assert len(FEATURE_NAMES) == len(first[0].features) == 4
