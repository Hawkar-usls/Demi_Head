using UnrealBuildTool;
public class JanusBlueprint : ModuleRules
{
    public JanusBlueprint(ReadOnlyTargetRules Target) : base(Target)
    {
        PrivateDependencyModuleNames.AddRange(new string[] {
            "Core", "CoreUObject", "Engine", "UnrealEd", "BlueprintGraph",
            "Kismet", "KismetCompiler", "AssetRegistry", "Json"
        });
    }
}
