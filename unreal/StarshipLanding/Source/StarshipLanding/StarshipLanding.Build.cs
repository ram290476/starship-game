using UnrealBuildTool;

public class StarshipLanding : ModuleRules
{
	public StarshipLanding(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		PublicDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine", "InputCore", "EnhancedInput", "UMG" });
		PrivateDependencyModuleNames.AddRange(new string[] { "Json", "Niagara", "CinematicCamera", "Slate", "SlateCore", "ProceduralMeshComponent", "LevelSequence", "MovieScene" });
	}
}
