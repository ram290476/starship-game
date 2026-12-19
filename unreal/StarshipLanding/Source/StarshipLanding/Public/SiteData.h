// Data-driven sites, pads and credits, loaded at runtime from Content/Data/*.json.
// Add a site by adding an object to Sites.json; no code change is needed.
#pragma once

#include "CoreMinimal.h"
#include "SiteData.generated.h"

USTRUCT(BlueprintType)
struct FPadInfo
{
	GENERATED_BODY()
	UPROPERTY(BlueprintReadOnly) FString Id;
	UPROPERTY(BlueprintReadOnly) FString Name;
	// Metres from the site origin: X east, Y south (Unreal axes, before the x100 to centimetres).
	UPROPERTY(BlueprintReadOnly) FVector2D LocalM = FVector2D::ZeroVector;
	UPROPERTY(BlueprintReadOnly) bool bHasTower = false;
	UPROPERTY(BlueprintReadOnly) FVector2D TowerLocalM = FVector2D::ZeroVector;
	UPROPERTY(BlueprintReadOnly) float TowerHeightM = 0.f;
	// True only where a public source says the tower can catch the ship (Starbase Pad B / OLP-2).
	UPROPERTY(BlueprintReadOnly) bool bShipCatch = false;
	UPROPERTY(BlueprintReadOnly) FString Status;
	UPROPERTY(BlueprintReadOnly) FString Source;
	// Optional EnvKit variant names (empty -> fallback to procedural ALaunchTowerProp / ALaunchPadProp).
	UPROPERTY(BlueprintReadOnly) FString TowerVariant;
	UPROPERTY(BlueprintReadOnly) FString MountVariant;
	// Data-driven pad surface/structure style key (issue #23) and per-pad scorch/wear [0..1].
	UPROPERTY(BlueprintReadOnly) FString PadStyle;
	UPROPERTY(BlueprintReadOnly) float Wear = 0.f;
	// active | ready | upgrade | future | planned | hypothetical | fictional (Sites.json "opsStatus").
	UPROPERTY(BlueprintReadOnly) FString OpsStatus;
	// A future pad: real and sourced, but not finished (SLC-37A/B).
	UPROPERTY(BlueprintReadOnly) bool bFuturePad = false;
	// Per-pad propellant farm (Starbase, Louisiana: "each pad has its own propellant farm").
	UPROPERTY(BlueprintReadOnly) bool bHasTankFarm = false;
	UPROPERTY(BlueprintReadOnly) FVector2D TankFarmLocalM = FVector2D::ZeroVector;
};

// A Gigabay (vehicle integration building). bOnTile = false: outside the site's terrain tile, listed only.
USTRUCT(BlueprintType)
struct FGigabayInfo
{
	GENERATED_BODY()
	UPROPERTY(BlueprintReadOnly) FString Id;
	UPROPERTY(BlueprintReadOnly) FString Name;
	UPROPERTY(BlueprintReadOnly) bool bOnTile = false;
	UPROPERTY(BlueprintReadOnly) FVector2D LocalM = FVector2D::ZeroVector;
	UPROPERTY(BlueprintReadOnly) float HeightM = 0.f;
	UPROPERTY(BlueprintReadOnly) FString Status;
};

USTRUCT(BlueprintType)
struct FSiteInfo
{
	GENERATED_BODY()
	UPROPERTY(BlueprintReadOnly) FString Id;
	UPROPERTY(BlueprintReadOnly) FString Name;
	UPROPERTY(BlueprintReadOnly) bool bFictional = false;
	// Real place, but no public source says Starship uses it (LC-39B).
	UPROPERTY(BlueprintReadOnly) bool bHypothetical = false;
	// Announced by SpaceX but not built; schematic layout (Starbase, Louisiana).
	UPROPERTY(BlueprintReadOnly) bool bPlanned = false;
	UPROPERTY(BlueprintReadOnly) FString Note;
	UPROPERTY(BlueprintReadOnly) FString Level;
	UPROPERTY(BlueprintReadOnly) FString TerrainId;
	UPROPERTY(BlueprintReadOnly) TArray<FPadInfo> Pads;
	UPROPERTY(BlueprintReadOnly) bool bHasTankFarm = false;
	UPROPERTY(BlueprintReadOnly) FVector2D TankFarmLocalM = FVector2D::ZeroVector;
	UPROPERTY(BlueprintReadOnly) bool bHasProductionSite = false;
	UPROPERTY(BlueprintReadOnly) FVector2D ProductionSiteLocalM = FVector2D::ZeroVector;
	UPROPERTY(BlueprintReadOnly) TArray<FGigabayInfo> Gigabays;
	UPROPERTY(BlueprintReadOnly) TArray<FString> Sources;
};

// Display data for a mission from Content/Data/Missions.json. The numbers that drive the simulation live in
// FlightCore::MissionCore (GetMissionCatalogue); tools/tests checks that both agree.
USTRUCT(BlueprintType)
struct FMissionInfo
{
	GENERATED_BODY()
	UPROPERTY(BlueprintReadOnly) FString Id;
	UPROPERTY(BlueprintReadOnly) FString Name;
	UPROPERTY(BlueprintReadOnly) FString Status;      // flown | planned | conceptual
	UPROPERTY(BlueprintReadOnly) FString Destination; // earth | moon | mars
	UPROPERTY(BlueprintReadOnly) FString Fact;        // first entry of "facts"
	UPROPERTY(BlueprintReadOnly) TArray<FString> PreferredSites;
	UPROPERTY(BlueprintReadOnly) TArray<FString> Sources;
};

USTRUCT(BlueprintType)
struct FDestinationInfo
{
	GENERATED_BODY()
	UPROPERTY(BlueprintReadOnly) FString Body; // earth | moon | mars
	UPROPERTY(BlueprintReadOnly) FString Name;
	UPROPERTY(BlueprintReadOnly) FString Level;
	UPROPERTY(BlueprintReadOnly) FString TerrainId;
	UPROPERTY(BlueprintReadOnly) FString Note;
};

USTRUCT(BlueprintType)
struct FCreditLine
{
	GENERATED_BODY()
	UPROPERTY(BlueprintReadOnly) FString Title;
	UPROPERTY(BlueprintReadOnly) FString Credit;
	UPROPERTY(BlueprintReadOnly) FString License;
	UPROPERTY(BlueprintReadOnly) FString Url;
	UPROPERTY(BlueprintReadOnly) bool bNonCommercial = false;
	UPROPERTY(BlueprintReadOnly) bool bDownloaded = false;
};

struct STARSHIPLANDING_API FSiteDatabase
{
	TArray<FSiteInfo> Sites;
	TArray<FDestinationInfo> Destinations;
	TArray<FMissionInfo> Missions;
	TArray<FCreditLine> Credits;

	// Reads Content/Data/Sites.json, Content/Data/Missions.json, Content/Data/MediaManifest.json and Content/Data/Terrain/*.json.
	static const FSiteDatabase& Get();
	const FSiteInfo* FindSite(const FString& Id) const;
	const FDestinationInfo* FindDestination(const FString& Body) const;
	const FMissionInfo* FindMission(const FString& Id) const;

	// Same flat-earth conversion as the web build (src/data/siteTypes.ts toLocal): metres east, south.
	static FVector2D LatLonToLocalM(double OriginLat, double OriginLon, double Lat, double Lon);

private:
	void Load();
};
