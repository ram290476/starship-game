// "Spaceport dusk" site look (Content/Data/SiteLook.json): dresses and lights every Earth launch site the way Ram's
// reference for Starbase, Louisiana shows it (an artist's video posted on X by @The_Serge_Ekofo, Dec 19, 2026):
// dusk light, a full stack standing beside every pad, lit towers with a red beacon, venting vapour, wet concrete,
// a wide avenue along the row of pads with blue edge lights, service vehicles, and a stack riding a transporter.
// Art direction only: every value is a game assumption and the site's status (PLANNED, FUTURE PAD, ...) is unchanged.
// The same layout is computed in Python by tools/verify/site_look.py for previz and tests. ?Look=day turns it off.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "SpaceportLook.generated.h"

struct FSiteInfo;
class UInstancedStaticMeshComponent;
class UMaterialInstanceDynamic;
class UMaterialInterface;
class UPointLightComponent;
class UProceduralMeshComponent;
class UStaticMeshComponent;

// Values from SiteLook.json (one look). Colours are linear RGB.
struct STARSHIPLANDING_API FSpaceportLook
{
	bool bValid = false;
	// Sun, sky, post-process.
	float SunElevationDeg = 5.f;
	float SunAzimuthDeg = 255.f;
	FLinearColor SunColor = FLinearColor(1.f, 0.62f, 0.38f);
	float SunIntensity = 3.5f;
	float FogDensity = 0.004f;
	FLinearColor FogInscattering = FLinearColor(0.85f, 0.52f, 0.36f);
	float ExposureBias = 0.7f;
	float Bloom = 0.8f;
	float WhiteTempK = 5200.f;
	float Saturation = 1.05f;
	// Ground.
	FLinearColor GroundColor = FLinearColor(0.30f, 0.31f, 0.33f);
	float GroundRoughness = 0.12f;
	float ApronRadiusM = 150.f;
	// Stacks.
	bool bStacksOnEveryPad = true;
	bool bSkipFlownPad = true;
	bool bVapour = true;
	// Tower lights.
	FLinearColor WorkColor = FLinearColor(1.f, 0.70f, 0.40f);
	float WorkSpacingM = 30.f;
	float WorkIntensityCd = 4000.f;
	float WorkRadiusM = 70.f;
	FLinearColor BeaconColor = FLinearColor(1.f, 0.06f, 0.03f);
	float BeaconBlinkHz = 0.5f;
	float BeaconIntensityCd = 2500.f;
	float FloodIntensityCd = 60000.f;
	float FloodRadiusM = 160.f;
	// Avenue.
	float AvenueOffsetM = 110.f;
	float AvenueWidthM = 40.f;
	float AvenueOverhangM = 150.f;
	FLinearColor EdgeLightColor = FLinearColor(0.25f, 0.5f, 1.f);
	float EdgeLightSpacingM = 20.f;
	FLinearColor CentreLineColor = FLinearColor(1.f, 0.72f, 0.18f);
	float CentreDashM = 6.f;
	float CentreGapM = 6.f;
	// Vehicles.
	int32 VehiclesPerPad = 2;
	FLinearColor HeadlightColor = FLinearColor(1.f, 0.96f, 0.88f);
	bool bTransporter = true;
	float TransporterSpeedMs = 3.f;
	FLinearColor TransporterLightColor = FLinearColor(1.f, 0.55f, 0.15f);

	// Loads a look from Content/Data/SiteLook.json; an empty name loads the file's "default" look.
	static FSpaceportLook Load(const FString& Name = FString());
};

UCLASS()
class STARSHIPLANDING_API ASpaceportLookActor : public AActor
{
	GENERATED_BODY()
public:
	ASpaceportLookActor();
	// Dresses the site. FlownPadId is the pad the player flies from; it gets no display stack.
	void Build(const FSiteInfo& Site, const FString& FlownPadId, const FSpaceportLook& InLook);
	// Turns the level's sun, fog and unbound post-process volumes to the look's dusk values (Earth only).
	static void ApplyLighting(UWorld* World, const FSpaceportLook& Look);
	virtual void Tick(float DeltaSeconds) override;

	UPROPERTY(VisibleAnywhere) TObjectPtr<USceneComponent> Root;

private:
	UMaterialInterface* LookMaterial(const TCHAR* Name) const;
	UMaterialInstanceDynamic* Emissive(const FLinearColor& Color, float Intensity);
	UInstancedStaticMeshComponent* MakeInstanced(UStaticMesh* Mesh, UMaterialInterface* Material);
	void AddStack(USceneComponent* Parent, const FVector& BaseCm, bool bVapourHere);
	UPointLightComponent* AddPointLight(const FVector& LocCm, const FLinearColor& Color, float IntensityCd, float RadiusM);

	FSpaceportLook Look;
	FVector AvenueStartCm = FVector::ZeroVector;
	FVector AvenueDir = FVector::ForwardVector;
	double AvenueLengthCm = 0.0;
	double TransporterTimeS = 0.0;
	UPROPERTY() TObjectPtr<USceneComponent> Transporter;
	UPROPERTY() TArray<TObjectPtr<UPointLightComponent>> BeaconLights;
	UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> BeaconMid;
	UPROPERTY() TArray<TObjectPtr<UStaticMeshComponent>> VapourPuffs;
	UPROPERTY() TArray<TObjectPtr<UProceduralMeshComponent>> StackMeshes;
	UPROPERTY() TArray<TObjectPtr<UMaterialInstanceDynamic>> Mids;
};
