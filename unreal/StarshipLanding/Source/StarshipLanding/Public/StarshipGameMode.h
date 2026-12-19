// Reads the flight selection from the level URL options (?Site=starbase?Pad=B?Vehicle=ship?Dest=earth),
// sets up the site from Sites.json, and spawns the vehicle. With no Site option it runs the setup menu.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "SiteData.h"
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
	UPROPERTY(BlueprintReadWrite) FString Mission = TEXT("descent"); // descent | full (Ship full-flight #27)

	FString ToOptions() const;
	static FFlightSelection FromOptions(const FString& Options);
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
	// Banner text for fictional (Illinois) or hypothetical (LC-39B) scenarios; empty for sourced ones.
	FString GetDisclaimer() const;
	AStarshipCinematicCamera* GetCinematicCamera() const { return CinematicCamera; }
	ARolloutTransportActor* GetRolloutTransport() const { return RolloutTransport; }
	AAerialLaunchDirector* GetAerialLaunchDirector() const { return AerialLaunchDirector; }

	void Fly(const FFlightSelection& InSelection);
	void ReturnToMenu();

	// Map used for the menu and for any level that has not been built yet (flat ground fallback).
	UPROPERTY(Config) FString FallbackMap = TEXT("/Engine/Maps/Entry");
	// Folder that holds the per-site levels named in Sites.json (L_Starbase, L_LC39B, ...).
	UPROPERTY(Config) FString MapsFolder = TEXT("/Game/Maps/");

private:
	void EnsureEnvironment();
	void SpawnSiteProps();

	FFlightSelection Selection;
	bool bMenu = true;
	bool bStartCinematic = false;
	UPROPERTY() TObjectPtr<AStarshipCinematicCamera> CinematicCamera;
	UPROPERTY() TObjectPtr<ARolloutTransportActor> RolloutTransport;
	UPROPERTY() TObjectPtr<AAerialLaunchDirector> AerialLaunchDirector;
};
