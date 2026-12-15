using UnrealBuildTool;

public class StarshipLandingTarget : TargetRules
{
	public StarshipLandingTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Game;
		DefaultBuildSettings = BuildSettingsVersion.Latest;
		IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
		ExtraModuleNames.Add("StarshipLanding");
	}
}
