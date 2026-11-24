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


def test_fuzzy_blank_context_line():
    """Blank context in patch (space-only line) may match a comment line on disk."""
    original = "/* indicator */\n.accordion-content {\n  max-height: 0;\n  overflow: hidden;\n}\n"
    patch = """@@ -1,4 +1,4 @@
 
 .accordion-content {
-  max-height: 0;
+  max-height: 1px;
  overflow: hidden;
 }"""
    new_text, err = apply_unified_patch_to_text(original, patch)
    assert err is None
    assert "max-height: 1px" in (new_text or "")


def test_tabs_and_spaces_context():
    original = ".x {\n\tcolor: red;\n}\n"
    patch = """@@ -1,2 +1,2 @@
 .x {
-    color: red;
+    color: blue;
 }"""
    new_text, err = apply_unified_patch_to_text(original, patch)
    assert err is None
    assert "color: blue" in (new_text or "")


def test_remove_anchor_when_context_wrong():
    original = "a\nb\ntarget-old\nb\nc\n"
    patch = """@@ -99,1 +99,1 @@
 wrong-context
-target-old
+target-new
 also-wrong"""
    new_text, err = apply_unified_patch_to_text(original, patch)
    assert err is None
    assert "target-new" in (new_text or "")
    assert "target-old" not in (new_text or "")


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