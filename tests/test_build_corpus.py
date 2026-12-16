from scripts.build_corpus import clean, sql_rows


def test_sql_is_read_as_text(tmp_path):
    f = tmp_path / "x.sql"
    f.write_text("INSERT INTO `t` VALUES (1,'it\\'s (wet), really; yes',NULL),(2,'second','');\nINSERT INTO `other` VALUES (3,'no');\n")
    assert list(sql_rows(f, "t")) == [["1", "it's (wet), really; yes", "NULL"], ["2", "second", ""]]


def test_clean_masks_and_drops_links():
    assert clean("RT @a: @b no water &amp; no reply https://t.co/x call 98765 43210") == "no water & no reply call [number]"
