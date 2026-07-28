from api.routes import pagination_items


def test_pagination_shows_every_page_for_small_catalogue() -> None:
    assert pagination_items(current_page=3, total_pages=5) == [1, 2, 3, 4, 5]


def test_pagination_compacts_large_catalogue_around_current_page() -> None:
    assert pagination_items(current_page=50, total_pages=100) == [
        1,
        None,
        48,
        49,
        50,
        51,
        52,
        None,
        100,
    ]
