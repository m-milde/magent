from tools.patch_apply import apply_unified_patch_to_text


def test_apply_simple_hunk():
    original = "alpha\nbeta\ngamma\n"
    patch = """@@ -1,3 +1,3 @@
 alpha
-beta
+beta2
 gamma"""
    new_text, err = apply_unified_patch_to_text(original, patch)
    assert err is None
    assert new_text == "alpha\nbeta2\ngamma\n"


def test_apply_fails_on_mismatch():
    original = "one\ntwo\n"
    patch = """@@ -1,2 +1,2 @@
 one
-nope
+two"""
    new_text, err = apply_unified_patch_to_text(original, patch)
    assert new_text is None
    assert err


def test_apply_no_hunks():
    new_text, err = apply_unified_patch_to_text("x\n", "no hunks here")
    assert new_text is None
    assert "hunk" in (err or "").lower()


def test_apply_wrong_line_number_but_matching_context():
    original = "line1\nalpha\nbeta\ngamma\n"
    patch = """--- a/x
+++ b/x
@@ -99,2 +99,3 @@
 alpha
-beta
+beta2
 gamma"""
    new_text, err = apply_unified_patch_to_text(original, patch)
    assert err is None
    assert "beta2" in (new_text or "")