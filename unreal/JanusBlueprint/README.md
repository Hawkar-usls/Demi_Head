# Native candidate — not built yet

Editor-only UE5 C++ plugin source, using original Kismet APIs. Copy into a disposable project's Plugins directory and build against the actual installed engine. No installed editor is assumed. No existing assets are overwritten.

1. Use tools/blueprint_head.py to compile and validate the five-node IR.
2. Build the Editor target with this plugin.
3. In the disposable editor console: `Janus.Blueprint.Create "absolute/path/graph.json" BP_Janus_Trial001`.
4. Verify the save message and actual Content/JanusSandbox/BP_Janus_Trial001.uasset, close and reopen editor, compile again, inspect graph.
5. In PIE, test instances with JanusCondition true and false, record output, engine version, asset hash and source SHA.
6. Repeat on a new asset for a MonkeyPatcher candidate; compare behavior and retain baseline.

This source is a narrow compile/save candidate, not a verified binary. Reload, PIE, native rollback, generic graph import, cross-repo GENESIS integration and neural training remain unverified. Exact UE version compatibility is not established. Do not use on a production project. The local IR patch evaluator never grants native application authority.

Official APIs: https://dev.epicgames.com/documentation/unreal-engine/API/Editor/UnrealEd/FKismetEditorUtilities
