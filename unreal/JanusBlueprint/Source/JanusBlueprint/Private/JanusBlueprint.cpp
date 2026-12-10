#include "Modules/ModuleManager.h"
#include "HAL/IConsoleManager.h"
#include "Misc/FileHelper.h"
#include "Misc/PackageName.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Engine/Blueprint.h"
#include "Engine/BlueprintGeneratedClass.h"
#include "GameFramework/Actor.h"
#include "Kismet/KismetSystemLibrary.h"
#include "Kismet2/KismetEditorUtilities.h"
#include "Kismet2/BlueprintEditorUtils.h"
#include "KismetCompiler.h"
#include "EdGraph/EdGraph.h"
#include "EdGraphSchema_K2.h"
#include "K2Node_Event.h"
#include "K2Node_IfThenElse.h"
#include "K2Node_CallFunction.h"
#include "K2Node_VariableGet.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "UObject/SavePackage.h"
#include "UObject/UnrealType.h"

DEFINE_LOG_CATEGORY_STATIC(LogJanusBlueprint, Log, All);

// Narrow adapter: only the exact five-node conditional-print IR topology.
// Never edits existing assets; requires explicit invocation in a disposable project.
static void CreateJanusBlueprint(const TArray<FString>& Args)
{
    auto Fail = [](const TCHAR* Why) { UE_LOG(LogJanusBlueprint, Error, TEXT("JANUS_NATIVE_HOLD: %s"), Why); };
    if (Args.Num() != 2) { Fail(TEXT("Expected validated IR file and new asset name")); return; }
    const FString Name = Args[1];
    if (Name.IsEmpty() || Name.Len() > 48 || !Name.StartsWith(TEXT("BP_Janus_"))) { Fail(TEXT("Invalid name")); return; }
    for (TCHAR C : Name) if (!FChar::IsAlnum(C) && C != TEXT('_')) { Fail(TEXT("Invalid character")); return; }
    FString Raw;
    if (!FFileHelper::LoadFileToString(Raw, *Args[0]) || Raw.Len() > 32768) { Fail(TEXT("IR read")); return; }
    TSharedPtr<FJsonObject> Root;
    if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Raw), Root) || !Root.IsValid()) { Fail(TEXT("IR parse")); return; }
    FString Schema;
    const TArray<TSharedPtr<FJsonValue>>* Nodes = nullptr;
    const TArray<TSharedPtr<FJsonValue>>* Links = nullptr;
    if (!Root->TryGetStringField(TEXT("schema"), Schema) || Schema != TEXT("janus.demihead.blueprint.ir.v1") ||
        !Root->TryGetArrayField(TEXT("nodes"), Nodes) || Nodes->Num() != 5 ||
        !Root->TryGetArrayField(TEXT("links"), Links) || Links->Num() != 4) { Fail(TEXT("Unsupported graph")); return; }
    TMap<FString, FString> Kinds;
    TMap<FString, FString> Values;
    for (const auto& Value : *Nodes)
    {
        const TSharedPtr<FJsonObject>* Obj = nullptr;
        const TSharedPtr<FJsonObject>* Params = nullptr;
        FString Id, Kind, Text;
        if (!Value->TryGetObject(Obj) || !(*Obj)->TryGetStringField(TEXT("id"), Id) ||
            !(*Obj)->TryGetStringField(TEXT("kind"), Kind) || Kinds.Contains(Id) ||
            !(*Obj)->TryGetObjectField(TEXT("params"), Params)) { Fail(TEXT("Invalid node")); return; }
        Kinds.Add(Id, Kind);
        if (Kind == TEXT("PrintString")) {
            if (!(*Params)->TryGetStringField(TEXT("text"), Text) || Text.Len() > 1024) { Fail(TEXT("Invalid text")); return; }
            Values.Add(Id, Text);
        } else if (Kind == TEXT("BoolInput")) {
            if (!(*Params)->TryGetStringField(TEXT("name"), Text) || Text.IsEmpty() || Text.Len() > 64) { Fail(TEXT("Invalid input name")); return; }
            Values.Add(Id, Text);
        }
    }
    if (Kinds.FindRef(TEXT("start")) != TEXT("BeginPlay") ||
        Kinds.FindRef(TEXT("input")) != TEXT("BoolInput") ||
        Kinds.FindRef(TEXT("branch")) != TEXT("Branch") ||
        Kinds.FindRef(TEXT("yes")) != TEXT("PrintString") ||
        Kinds.FindRef(TEXT("no")) != TEXT("PrintString")) { Fail(TEXT("Unsupported topology")); return; }
    TSet<FString> Expected = {TEXT("start:then>branch:exec"), TEXT("input:value>branch:condition"),
        TEXT("branch:true>yes:exec"), TEXT("branch:false>no:exec")};
    for (const auto& Value : *Links)
    {
        const TSharedPtr<FJsonObject>* Obj = nullptr;
        const TArray<TSharedPtr<FJsonValue>> *From = nullptr, *To = nullptr;
        if (!Value->TryGetObject(Obj) || !(*Obj)->TryGetArrayField(TEXT("from"), From) ||
            !(*Obj)->TryGetArrayField(TEXT("to"), To) || From->Num() != 2 || To->Num() != 2) { Fail(TEXT("Invalid edge")); return; }
        FString Key = (*From)[0]->AsString() + TEXT(":") + (*From)[1]->AsString() + TEXT(">") + (*To)[0]->AsString() + TEXT(":") + (*To)[1]->AsString();
        if (Expected.Remove(Key) != 1) { Fail(TEXT("Unsupported edge")); return; }
    }
    const FString PackageName = TEXT("/Game/JanusSandbox/") + Name;
    if (FindPackage(nullptr, *PackageName) || FPackageName::DoesPackageExist(PackageName)) { Fail(TEXT("Asset exists; no overwrite")); return; }
    UPackage* Package = CreatePackage(*PackageName);
    UBlueprint* BP = FKismetEditorUtilities::CreateBlueprint(AActor::StaticClass(), Package, FName(*Name),
        BPTYPE_Normal, UBlueprint::StaticClass(), UBlueprintGeneratedClass::StaticClass(), FName(TEXT("Janus")));
    if (!BP || BP->UbergraphPages.Num() == 0) { Fail(TEXT("Asset creation")); return; }
    UEdGraph* Graph = BP->UbergraphPages[0];
    const UEdGraphSchema_K2* K2 = GetDefault<UEdGraphSchema_K2>();
    // This asset is new; remove template event nodes before constructing the graph.
    const TArray<UEdGraphNode*> Existing = [&]() { TArray<UEdGraphNode*> R; for (UEdGraphNode* N : Graph->Nodes) R.Add(N); return R; }();
    for (UEdGraphNode* N : Existing) FBlueprintEditorUtils::RemoveNode(BP, N, true);
    // Fixed member name; IR input name retained in its comment for traceability.
    FEdGraphPinType BoolType; BoolType.PinCategory = UEdGraphSchema_K2::PC_Boolean;
    const FName VarName(TEXT("JanusCondition"));
    if (!FBlueprintEditorUtils::AddMemberVariable(BP, VarName, BoolType, TEXT("false"))) { Fail(TEXT("Variable")); return; }

    FGraphNodeCreator<UK2Node_Event> EC(*Graph);
    UK2Node_Event* Event = EC.CreateNode();
    Event->EventReference.SetExternalMember(FName(TEXT("ReceiveBeginPlay")), AActor::StaticClass());
    Event->bOverrideFunction = true; EC.Finalize();
    FGraphNodeCreator<UK2Node_VariableGet> VC(*Graph);
    UK2Node_VariableGet* Get = VC.CreateNode();
    Get->VariableReference.SetSelfMember(VarName);
    Get->NodeComment = Values.FindRef(TEXT("input"));
    Get->NodePosY = 180; VC.Finalize();
    FGraphNodeCreator<UK2Node_IfThenElse> BC(*Graph);
    UK2Node_IfThenElse* Branch = BC.CreateNode();
    Branch->NodePosX = 300; BC.Finalize();
    auto Print = [&](const FString& Text, int32 Y) {
        FGraphNodeCreator<UK2Node_CallFunction> PC(*Graph);
        UK2Node_CallFunction* Node = PC.CreateNode();
        Node->SetFromFunction(UKismetSystemLibrary::StaticClass()->FindFunctionByName(TEXT("PrintString")));
        Node->NodePosX = 650; Node->NodePosY = Y; PC.Finalize();
        if (UEdGraphPin* P = Node->FindPin(TEXT("InString"))) P->DefaultValue = Text;
        return Node;
    };
    UK2Node_CallFunction* Yes = Print(Values.FindRef(TEXT("yes")), 0);
    UK2Node_CallFunction* No = Print(Values.FindRef(TEXT("no")), 240);
    auto Connect = [&](UEdGraphPin* A, UEdGraphPin* B) { return A && B && K2->TryCreateConnection(A, B); };
    if (!Connect(Event->FindPin(UEdGraphSchema_K2::PN_Then), Branch->GetExecPin()) ||
        !Connect(Get->GetValuePin(), Branch->GetConditionPin()) ||
        !Connect(Branch->GetThenPin(), Yes->FindPin(UEdGraphSchema_K2::PN_Execute)) ||
        !Connect(Branch->GetElsePin(), No->FindPin(UEdGraphSchema_K2::PN_Execute))) { Fail(TEXT("K2 connection")); return; }
    FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(BP);
    FKismetEditorUtilities::CompileBlueprint(BP);
    if (BP->Status == BS_Error || !BP->GeneratedClass) { Fail(TEXT("Kismet compile")); return; }
    FAssetRegistryModule::AssetCreated(BP);
    Package->MarkPackageDirty();
    FString Filename = FPackageName::LongPackageNameToFilename(PackageName, FPackageName::GetAssetPackageExtension());
    FSavePackageArgs SaveArgs; SaveArgs.TopLevelFlags = RF_Public | RF_Standalone;
    if (!UPackage::SavePackage(Package, BP, *Filename, SaveArgs)) { Fail(TEXT("SavePackage")); return; }
    UE_LOG(LogJanusBlueprint, Display, TEXT("JANUS_NATIVE_SAVED %s; reload and PIE behavior still required"), *Filename);
}

class FJanusBlueprintModule : public IModuleInterface
{
    IConsoleObject* Command = nullptr;
public:
    void StartupModule() override {
        Command = IConsoleManager::Get().RegisterConsoleCommand(TEXT("Janus.Blueprint.Create"),
            TEXT("Create a new sandbox conditional Blueprint from validated R1 IR."),
            FConsoleCommandWithArgsDelegate::CreateStatic(&CreateJanusBlueprint), ECVF_Default);
    }
    void ShutdownModule() override { if (Command) IConsoleManager::Get().UnregisterConsoleObject(Command); }
};
IMPLEMENT_MODULE(FJanusBlueprintModule, JanusBlueprint)
