// Continuous 7-step Starbase aerial launch-to-landing sequence director (#43).
// Evaluates a single zero-cut Catmull-Rom aerial camera spline from the Starbase Production Site
// (Gigabay / Mega Bays / Starfactory) along TX 4 to Pad 2 (OLP-2), through Booster Lift,
// Static Fire + water deluge, Ship Stacking, Full Stack Launch (33-Raptor plume),
// Booster Gulf of Mexico ocean splashdown, and Ship plasma-sheath re-entry + Tower B catch.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "AerialLaunchDirector.generated.h"

class AProductionSiteProp;
class ARolloutTransportActor;
class ATowerKitActor;
class UCineCameraComponent;

UENUM(BlueprintType)
enum class EAerialSequenceStep : uint8
{
	RolloutTransport = 1,
	BoosterLift = 2,
	BoosterStaticFire = 3,
	ShipStacking = 4,
	FullStackLaunch = 5,
	BoosterOceanSplashdown = 6,
	ShipPlasmaReentryAndCatch = 7
};

UENUM(BlueprintType)
enum class EPlasmaSheathState : uint8
{
	None,
	PeakIonization,
	Cooling,
	Extinguished
};

USTRUCT(BlueprintType)
struct STARSHIPLANDING_API FPlasmaSheathParams
{
	GENERATED_BODY()

	UPROPERTY(BlueprintReadOnly, Category = "Starbase|VFX") EPlasmaSheathState State = EPlasmaSheathState::None;
	UPROPERTY(BlueprintReadOnly, Category = "Starbase|VFX") float Intensity = 0.0f;
	UPROPERTY(BlueprintReadOnly, Category = "Starbase|VFX") FLinearColor ShockLayerColor = FLinearColor(0.85f, 0.36f, 0.94f, 0.88f);
	UPROPERTY(BlueprintReadOnly, Category = "Starbase|VFX") FLinearColor StagnationGlowColor = FLinearColor(1.0f, 0.94f, 0.97f, 1.0f);
	UPROPERTY(BlueprintReadOnly, Category = "Starbase|VFX") FLinearColor TrailingWakeColor = FLinearColor(1.0f, 0.58f, 0.27f, 0.72f);
	UPROPERTY(BlueprintReadOnly, Category = "Starbase|VFX") float EnvelopeRadiusM = 6.8f;
	UPROPERTY(BlueprintReadOnly, Category = "Starbase|VFX") float EnvelopeLengthM = 54.0f;
};

USTRUCT(BlueprintType)
struct STARSHIPLANDING_API FOceanSplashdownParams
{
	GENERATED_BODY()

	UPROPERTY(BlueprintReadOnly, Category = "Starbase|VFX") bool bActive = false;
	UPROPERTY(BlueprintReadOnly, Category = "Starbase|VFX") FVector SplashdownWorldCm = FVector(135000.0, -18000.0, 0.0);
	UPROPERTY(BlueprintReadOnly, Category = "Starbase|VFX") float WaveHeightM = 1.6f;
	UPROPERTY(BlueprintReadOnly, Category = "Starbase|VFX") float SprayAlpha = 0.0f;
	UPROPERTY(BlueprintReadOnly, Category = "Starbase|VFX") float FoamRingRadiusM = 0.0f;
	UPROPERTY(BlueprintReadOnly, Category = "Starbase|VFX") float ImpactProgress = 0.0f;
};

USTRUCT(BlueprintType)
struct STARSHIPLANDING_API FAerialCameraKeyframe
{
	GENERATED_BODY()

	UPROPERTY(BlueprintReadOnly, Category = "Starbase|Aerial") float TimeS = 0.0f;
	UPROPERTY(BlueprintReadOnly, Category = "Starbase|Aerial") FVector PositionWorldCm = FVector::ZeroVector;
	UPROPERTY(BlueprintReadOnly, Category = "Starbase|Aerial") FVector LookAtWorldCm = FVector::ZeroVector;
	UPROPERTY(BlueprintReadOnly, Category = "Starbase|Aerial") float FovDeg = 48.0f;
	UPROPERTY(BlueprintReadOnly, Category = "Starbase|Aerial") EAerialSequenceStep Step = EAerialSequenceStep::RolloutTransport;
};

USTRUCT(BlueprintType)
struct STARSHIPLANDING_API FAerialCameraSample
{
	GENERATED_BODY()

	UPROPERTY(BlueprintReadOnly, Category = "Starbase|Aerial") float TimeS = 0.0f;
	UPROPERTY(BlueprintReadOnly, Category = "Starbase|Aerial") EAerialSequenceStep Step = EAerialSequenceStep::RolloutTransport;
	UPROPERTY(BlueprintReadOnly, Category = "Starbase|Aerial") float StepProgress = 0.0f;
	UPROPERTY(BlueprintReadOnly, Category = "Starbase|Aerial") FVector CameraWorldCm = FVector::ZeroVector;
	UPROPERTY(BlueprintReadOnly, Category = "Starbase|Aerial") FVector LookAtWorldCm = FVector::ZeroVector;
	UPROPERTY(BlueprintReadOnly, Category = "Starbase|Aerial") float FovDeg = 48.0f;
	UPROPERTY(BlueprintReadOnly, Category = "Starbase|Aerial") float PlumeIntensity = 0.0f;
	UPROPERTY(BlueprintReadOnly, Category = "Starbase|Aerial") float DelugeIntensity = 0.0f;
	UPROPERTY(BlueprintReadOnly, Category = "Starbase|Aerial") FPlasmaSheathParams PlasmaSheath;
	UPROPERTY(BlueprintReadOnly, Category = "Starbase|Aerial") FOceanSplashdownParams OceanSplashdown;
};

UCLASS()
class STARSHIPLANDING_API AAerialLaunchDirector : public AActor
{
	GENERATED_BODY()

public:
	AAerialLaunchDirector();

	UFUNCTION(BlueprintCallable, Category = "Starbase|Aerial")
	void Configure(AProductionSiteProp* InProductionSite, ARolloutTransportActor* InRolloutTransport, ATowerKitActor* InTargetTower);

	UFUNCTION(BlueprintCallable, Category = "Starbase|Aerial")
	bool LoadTimelineFromJson(const FString& RelativeContentPath = TEXT("Data/AerialSequence_Starbase.json"));

	UFUNCTION(BlueprintCallable, Category = "Starbase|Aerial")
	FAerialCameraSample EvaluateAtTime(float TimeS) const;

	UFUNCTION(BlueprintCallable, Category = "Starbase|Aerial")
	void ApplyAtTime(float TimeS);

	UFUNCTION(BlueprintCallable, Category = "Starbase|Aerial")
	void PlaySequence();

	UFUNCTION(BlueprintCallable, Category = "Starbase|Aerial")
	void StopSequence();

	UFUNCTION(BlueprintCallable, Category = "Starbase|Aerial")
	float GetTotalDurationS() const { return TotalDurationS; }

	virtual void Tick(float DeltaSeconds) override;

	UPROPERTY(VisibleAnywhere) TObjectPtr<USceneComponent> Root;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UCineCameraComponent> AerialCamera;

	UPROPERTY(BlueprintReadOnly, Category = "Starbase|Aerial") bool bPlaying = false;
	UPROPERTY(BlueprintReadOnly, Category = "Starbase|Aerial") float CurrentTimeS = 0.0f;
	UPROPERTY(BlueprintReadOnly, Category = "Starbase|Aerial") float TotalDurationS = 28.0f;
	UPROPERTY(BlueprintReadOnly, Category = "Starbase|Aerial") FAerialCameraSample LastSample;

private:
	void BuildDefaultKeyframes();
	static FVector EvalCatmullRom(const FVector& P0, const FVector& P1, const FVector& P2, const FVector& P3, float U);

	TArray<FAerialCameraKeyframe> Keyframes;
	TWeakObjectPtr<AProductionSiteProp> ProductionSite;
	TWeakObjectPtr<ARolloutTransportActor> RolloutTransport;
	TWeakObjectPtr<ATowerKitActor> TargetTower;
};
