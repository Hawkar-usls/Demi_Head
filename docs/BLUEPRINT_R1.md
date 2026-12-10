# DEMI HEAD — Blueprint R1 candidate

A bounded graph programming reference head in the original Demi_Head repository.
The typed JSON IR is NOT an Unreal asset, Unreal clipboard format, or full Blueprint language.
It implements a structured conditional-print compiler, typed execution/data pins,
graph inspection, SHA-256 identity and a local trace simulator. No model inference,
arbitrary code, editor effects, or external execution is enabled.

## Run
```sh
python -m unittest discover -s tests -p test_blueprint_head.py -v
python tools/blueprint_head.py compile examples/blueprint_intent.json
```

## Next admission gates
- RUBICON: version-matched Unreal Editor C++ adapter; create nodes with supported editor APIs,
  connect with K2 schema, compile with FKismetEditorUtilities, save and reload an actual asset.
- GRAF/NIMB: transport immutable graphs and receipts after integration tests; no authority transfer.
- AUTODIDACT: train a real graph generator on licensed examples, compare held-out tasks and retain previous skills.
- EGO/SNAP!: independent exam on actual editor compile and runtime behavior, regression check, GS HOLD until measured.
- KEY/ROWAN: public standard GitHub runners only, no paid services, no automatic use of the user's PC.
- GENESIS: first real task should be an agent behavior graph with bounded side effects.

No live cross-organ integration, independent exam, neural learning or Unreal execution is established by this candidate.

References:
- https://dev.epicgames.com/documentation/en-us/unreal-engine/nodes-in-unreal-engine
- https://dev.epicgames.com/documentation/en-us/unreal-engine/compiler-overview-for-blueprints-visual-scripting-in-unreal-engine
- https://dev.epicgames.com/documentation/unreal-engine/API/Editor/UnrealEd/FKismetEditorUtilities
