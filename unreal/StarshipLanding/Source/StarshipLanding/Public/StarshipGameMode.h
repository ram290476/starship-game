// Reads the flight selection from the level URL options (?Site=starbase?Pad=B?Vehicle=ship?Dest=earth),
// sets up the site from Sites.json, and spawns the vehicle. With no Site option it runs the setup menu.
// Render options (used by tools/unreal/render_scenarios.py for Movie Render Queue shots, see unreal/README.md,
// "Rendering the scenarios"): ?Cam=cine ?SkipTimeline=1 ?StartAt=<s> ?Shot=ground|tower|surface
// ?CamOffset=<east>,<south>,<up> (metres from the pad) ?Fill=<0..1> ?Quality=cine ?Hud=0
// ?Sync=seq (the flight follows the LS_Render_* Level Sequence clock that Movie Render Queue drives).
// Site look (Content/Data/SiteLook.json, ASpaceportLookActor): the "spaceport_dusk" look is on by default on Earth;
// ?Look=day keeps the plain daylight sites, ?Look=<name> picks another look from the file.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "SiteData.h"
#include "FlightCore/MissionCore.h"
#include "StarshipGameMode.generated.h"

class AStarshipPawn;
class AStarshipCinematicCamera;
class ARolloutTransportActor;
class AAerialLaunchDirector;

USTRUCT(BlueprintType)
struct FFlightSelection
{
	GENERATED_BODY()
	UPROPERTY(BlueprintReadWrite) FString SiteId = TEXT("starbase");
	UPROPERTY(BlueprintReadWrite) FString PadId = TEXT("A");
	UPROPERTY(BlueprintReadWrite) FString Vehicle = TEXT("booster"); // ship | booster
	UPROPERTY(BlueprintReadWrite) FString Body = TEXT("earth");      // earth | moon | mars
	// descent | full (full flight, #27/#28) | a mission id from Missions.json (starlink_v3, moon_crew, ...)
	UPROPERTY(BlueprintReadWrite) FString Mission = TEXT("descent");

	FString ToOptions() const;
	static FFlightSelection FromOptions(const FString& Options);
	// The catalogue mission this selection names, or nullptr for descent / full flight.
	const FlightCore::FMissionSpec* GetMissionSpec() const;
	// Where the flyable end of the selection happens: the mission's destination for a ship that lands there,
	// Earth for the booster catch and for ships that stay in Earth orbit; Body otherwise.
	FString TerminalBody() const;
};

UCLASS(Config = Game)
class STARSHIPLANDING_API AStarshipGameMode : public AGameModeBase
{
	GENERATED_BODY()

public:
	AStarshipGameMode();

	virtual void InitGame(const FString& MapName, const FString& Options, FString& ErrorMessage) override;
	virtual void HandleStartingNewPlayer_Implementation(APlayerController* NewPlayer) override;

	bool IsMenu() const { return bMenu; }
	const FFlightSelection& GetSelection() const { return Selection; }
	const FSiteInfo* GetSite() const;
	const FPadInfo* GetPad() const;
	FString GetScenarioLabel() const;
	// Banner text for fictional (Illinois), hypothetical (LC-39B) or planned (Starbase, Louisiana) scenarios;
	// empty for sourced ones.
	FString GetDisclaimer() const;
	AStarshipCinematicCamera* GetCinematicCamera() const { return CinematicCamera; }
	ARolloutTransportActor* GetRolloutTransport() const { return RolloutTransport; }
	AAerialLaunchDirector* GetAerialLaunchDirector() const { return AerialLaunchDirector; }
	// ?Quality=cine: start in the Cinematic render preset (as if G was pressed).
	bool WantsCinematicQuality() const { return bStartCinematicQuality; }
	// ?Hud=0: no telemetry overlay or canvas HUD, for clean captures.
	bool IsHudHidden() const { return bHideHud; }
	// Render shots can show only the mission clock (T+hh:mm:ss) with the HUD hidden, as broadcasts do.
	bool ShowsClock() const { return bShowClock; }

	void Fly(const FFlightSelection& InSelection);
	void ReturnToMenu();

	// Map used for the menu and for any level that has not been built yet (flat ground fallback).
	UPROPERTY(Config) FString FallbackMap = TEXT("/Engine/Maps/Entry");
	// Folder that holds the per-site levels named in Sites.json (L_Starbase, L_LC39B, ...).
	UPROPERTY(Config) FString MapsFolder = TEXT("/Game/Maps/");

private:
	void EnsureEnvironment();
	void SpawnSiteProps();
	void PlaceCinematicCamera(class AStarshipPawn* Vessel, const FVector& PadCm, bool bCatch, APlayerController* NewPlayer);

	FFlightSelection Selection;
	bool bMenu = true;
	bool bStartCinematic = false;
	// Render options (see the header comment).
	bool bSkipTimeline = false;
	double StartAtS = 0.0;
	FString ShotOverride;
	bool bHasCamOffset = false;
	FVector CamOffsetM = FVector::ZeroVector;
	float FillOverride = 0.f;
	bool bStartCinematicQuality = false;
	// Render shot camera options (?Aim= ?Focal= ?Dolly= ?Shake= ?FStop= ?Slowmo= ?Clock=1).
	float AimAlong = 0.f;
	float FixedFocalMm = 0.f;
	FVector DollyMs = FVector::ZeroVector;
	float ShakeAmount = 0.f;
	float FStop = 0.f;
	double Slowmo = 1.0;
	bool bShowClock = false;
	bool bHideHud = false;
	bool bSyncToSequence = false;
	// Empty: SiteLook.json's default look; "day": none.
	FString LookName;
	UPROPERTY() TObjectPtr<AStarshipCinematicCamera> CinematicCamera;
	UPROPERTY() TObjectPtr<ARolloutTransportActor> RolloutTransport;
	UPROPERTY() TObjectPtr<AAerialLaunchDirector> AerialLaunchDirector;
};
