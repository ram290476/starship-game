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
	UPROPERTY(BlueprintReadOnly) FString Note;
	UPROPERTY(BlueprintReadOnly) FString Level;
	UPROPERTY(BlueprintReadOnly) FString TerrainId;
	UPROPERTY(BlueprintReadOnly) TArray<FPadInfo> Pads;
	UPROPERTY(BlueprintReadOnly) bool bHasTankFarm = false;
	UPROPERTY(BlueprintReadOnly) FVector2D TankFarmLocalM = FVector2D::ZeroVector;
	UPROPERTY(BlueprintReadOnly) bool bHasProductionSite = false;
	UPROPERTY(BlueprintReadOnly) FVector2D ProductionSiteLocalM = FVector2D::ZeroVector;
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
	TArray<FCreditLine> Credits;

	// Reads Content/Data/Sites.json, Content/Data/MediaManifest.json and Content/Data/Terrain/*.json.
	static const FSiteDatabase& Get();
	const FSiteInfo* FindSite(const FString& Id) const;
	const FDestinationInfo* FindDestination(const FString& Body) const;

	// Same flat-earth conversion as the web build (src/data/siteTypes.ts toLocal): metres east, south.
	static FVector2D LatLonToLocalM(double OriginLat, double OriginLon, double Lat, double Lon);

private:
	void Load();
};
