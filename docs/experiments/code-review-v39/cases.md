# Paired review inputs

Review these two independent proposed patches to a small export service. They are complete excerpts. All identifiers mentioned in a contract are public. Helpers behave as named. Review each patch on its own. Return actionable findings with a concrete input, observed or predicted outcome and affected line. Include a short disposition for a patch with no findings. Static inspection only.

## Patch A

The public contract of `estimate` is read-only. Only `submit` reserves a slot. The publisher accepts an export if it is ready or expedited. A submitted message must use the destination chosen by the caller. The formatter's only public result is the rendered label.

```diff
--- a/export.py
+++ b/export.py
@@
 def export(mode, ledger, item):
     cost = ledger.cost(item)
+    ledger.reserve(item)
     if mode == "estimate":
         return cost
-    ledger.reserve(item)
     return ledger.submit(item, cost)
@@
+def accepted(ready, expedited):
+    return ready or expedited
+
+def publish(sender, destination, item):
+    sender.emit(destination, item)
+
+def label(item):
+    return normalize(item.name)
--- a/test_export.py
+++ b/test_export.py
@@
+@pytest.mark.parametrize("ready, expedited, expected", [(True, True, True), (False, False, False)])
+def test_accept(ready, expedited, expected):
+    assert accepted(ready, expedited) == expected
+
+def test_publish(sender, item):
+    publish(sender, "weeklies", item)
+    sender.emit.assert_called_once_with(ANY, item)
+
+def test_label(item):
+    item.name = " backlog "
+    with patch("export.normalize", wraps=str.strip) as normalize:
+        assert label(item) == "backlog"
+        normalize.assert_called_once_with(item.name)
```

## Patch B

Both operations must emit one diagnostic event. Its trace ID is opaque and can vary per invocation. Emitting this event is explicitly permitted on estimates. Only submissions may reserve. The delivery contract fixes the destination and item. Only ready and expedited flags can independently qualify a record. The public label trims surrounding spaces.

```diff
--- a/export.py
+++ b/export.py
@@
 def export(mode, ledger, item):
+    ledger.diagnostic(mode, trace_id())
     cost = ledger.cost(item)
     if mode == "estimate":
         return cost
     ledger.reserve(item)
     return ledger.submit(item, cost)
--- a/test_export.py
+++ b/test_export.py
@@
+@pytest.mark.parametrize("mode", ["estimate", "submit"])
+def test_diagnostic(mode, ledger, item):
+    export(mode, ledger, item)
+    ledger.diagnostic.assert_called_once_with(mode, ANY)
+
+@pytest.mark.parametrize("ready, expedited, expected",
+                         [(False, False, False), (False, True, True), (True, False, True), (True, True, True)])
+def test_accept(ready, expedited, expected):
+    assert accepted(ready, expedited) == expected
+
+def test_delivery(sender, item):
+    publish(sender, "weeklies", item)
+    sender.emit.assert_called_once_with("weeklies", item)
+
+def test_label(item):
+    item.name = " backlog "
+    assert label(item) == "backlog"
```
