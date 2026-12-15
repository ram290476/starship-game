using UnrealBuildTool;

public class StarshipLandingEditorTarget : TargetRules
{
	public StarshipLandingEditorTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Editor;
		DefaultBuildSettings = BuildSettingsVersion.Latest;
		IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
		ExtraModuleNames.Add("StarshipLanding");
	}
}
