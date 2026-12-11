from egyptian_law import clean_extracted, search_key, to_arabic_indic, to_western_digits


def test_clean_extracted_drops_bidi_controls():
    assert clean_extracted("\u202bالمادة\u202c الأولى") == "المادة الأولى"


def test_clean_extracted_repairs_lam_alef():
    # The PDFs store the ligature in visual order: alef before lam.
    assert clean_extracted("األحكام العامة") == "الأحكام العامة"
    assert clean_extracted("اإللكتروني") == "الإلكتروني"


def test_clean_extracted_leaves_correct_text_alone():
    text = "قانون مكافحة جرائم تقنية المعلومات"
    assert clean_extracted(text) == text


def test_search_key_folds_spelling():
    assert search_key("الأحكام") == search_key("الاحكام")
    assert search_key("مَادَّة") == search_key("مادة")
    assert search_key("١٢٣") == "123"


def test_digits_round_trip():
    assert to_western_digits("١٢٣٤") == "1234"
    assert to_arabic_indic("1234") == "١٢٣٤"
