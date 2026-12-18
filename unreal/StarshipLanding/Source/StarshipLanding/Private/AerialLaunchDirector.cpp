// Continuous 7-step Starbase aerial launch-to-landing sequence director (#43).
#include "AerialLaunchDirector.h"
#include "CineCameraComponent.h"
#include "LaunchSiteProps.h"
#include "RolloutTransportActor.h"
#include "TowerKitActor.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Dom/JsonObject.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

namespace
{
	EAerialSequenceStep StepFromIndex(int32 Index)
	{
		switch (Index)
		{
		case 1: return EAerialSequenceStep::RolloutTransport;
		case 2: return EAerialSequenceStep::BoosterLift;
		case 3: return EAerialSequenceStep::BoosterStaticFire;
		case 4: return EAerialSequenceStep::ShipStacking;
		case 5: return EAerialSequenceStep::FullStackLaunch;
		case 6: return EAerialSequenceStep::BoosterOceanSplashdown;
		case 7: return EAerialSequenceStep::ShipPlasmaReentryAndCatch;
		default: return EAerialSequenceStep::RolloutTransport;
		}
	}

	EAerialSequenceStep StepForTime(float TimeS, float& OutStepProgress)
	{
		if (TimeS < 5.5f)  { OutStepProgress = FMath::Clamp(TimeS / 5.5f, 0.f, 1.f); return EAerialSequenceStep::RolloutTransport; }
		if (TimeS < 8.5f)  { OutStepProgress = FMath::Clamp((TimeS - 5.5f) / 3.0f, 0.f, 1.f); return EAerialSequenceStep::BoosterLift; }
		if (TimeS < 11.5f) { OutStepProgress = FMath::Clamp((TimeS - 8.5f) / 3.0f, 0.f, 1.f); return EAerialSequenceStep::BoosterStaticFire; }
		if (TimeS < 14.5f) { OutStepProgress = FMath::Clamp((TimeS - 11.5f) / 3.0f, 0.f, 1.f); return EAerialSequenceStep::ShipStacking; }
		if (TimeS < 18.5f) { OutStepProgress = FMath::Clamp((TimeS - 14.5f) / 4.0f, 0.f, 1.f); return EAerialSequenceStep::FullStackLaunch; }
		if (TimeS < 23.0f) { OutStepProgress = FMath::Clamp((TimeS - 18.5f) / 4.5f, 0.f, 1.f); return EAerialSequenceStep::BoosterOceanSplashdown; }
		OutStepProgress = FMath::Clamp((TimeS - 23.0f) / 5.0f, 0.f, 1.f);
		return EAerialSequenceStep::ShipPlasmaReentryAndCatch;
	}
}

AAerialLaunchDirector::AAerialLaunchDirector()
{
	PrimaryActorTick.bCanEverTick = true;
	Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	SetRootComponent(Root);

	AerialCamera = CreateDefaultSubobject<UCineCameraComponent>(TEXT("AerialCamera"));
	AerialCamera->SetupAttachment(Root);
	AerialCamera->Filmback.SensorWidth = 36.0f;
	AerialCamera->Filmback.SensorHeight = 20.25f;
	AerialCamera->CurrentAperture = 4.0f;

	BuildDefaultKeyframes();
}

void AAerialLaunchDirector::Configure(AProductionSiteProp* InProductionSite, ARolloutTransportActor* InRolloutTransport, ATowerKitActor* InTargetTower)
{
	ProductionSite = InProductionSite;
	RolloutTransport = InRolloutTransport;
	TargetTower = InTargetTower;
	LoadTimelineFromJson();
	ApplyAtTime(0.0f);
}

void AAerialLaunchDirector::BuildDefaultKeyframes()
{
	Keyframes.Reset();
	auto AddKf = [this](float T, FVector PosM, FVector LookM, float Fov, int32 StepIdx)
	{
		FAerialCameraKeyframe Kf;
		Kf.TimeS = T;
		Kf.PositionWorldCm = PosM * 100.0;
		Kf.LookAtWorldCm = LookM * 100.0;
		Kf.FovDeg = Fov;
		Kf.Step = StepFromIndex(StepIdx);
		Keyframes.Add(Kf);
	};
	AddKf(0.0f,  FVector(-3580.73, 1376.05, 185.0), FVector(-3330.73, 1131.05,  48.0), 48.0f, 1);
	AddKf(5.5f,  FVector( -580.0,    95.0,  135.0), FVector( -364.0,   -85.0,   52.0), 45.0f, 2);
	AddKf(8.5f,  FVector( -440.0,   120.0,   95.0), FVector( -364.0,   -75.0,   42.0), 45.0f, 3);
	AddKf(11.5f, FVector( -195.0,    35.0,  118.0), FVector( -364.0,   -82.0,   82.0), 44.0f, 4);
	AddKf(14.5f, FVector( -140.0,   125.0,  138.0), FVector( -364.0,   -76.0,   78.0), 48.0f, 5);
	AddKf(18.5f, FVector(  520.0,   160.0,  250.0), FVector( 1120.0,  -160.0,  260.0), 50.0f, 6);
	AddKf(21.4f, FVector( 1135.0,    60.0,   78.0), FVector( 1350.0,  -180.0,   34.0), 45.0f, 6);
	AddKf(24.4f, FVector(  160.0,   140.0,  240.0), FVector( -190.0,  -110.0,  355.0), 48.0f, 7);
	AddKf(28.0f, FVector( -215.0,    60.0,  122.0), FVector( -364.0,   -82.0,   90.0), 40.0f, 7);
	TotalDurationS = 28.0f;
}

bool AAerialLaunchDirector::LoadTimelineFromJson(const FString& RelativeContentPath)
{
	const FString FullPath = FPaths::Combine(FPaths::ProjectContentDir(), RelativeContentPath);
	FString RawJson;
	if (!FFileHelper::LoadFileToString(RawJson, *FullPath))
	{
		return false;
	}

	TSharedPtr<FJsonObject> RootObj;
	const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(RawJson);
	if (!FJsonSerializer::Deserialize(Reader, RootObj) || !RootObj.IsValid())
	{
		return false;
	}

	double ParsedDuration = 28.0;
	if (RootObj->TryGetNumberField(TEXT("total_duration_s"), ParsedDuration) && ParsedDuration > 0.0)
	{
		TotalDurationS = static_cast<float>(ParsedDuration);
	}

	const TArray<TSharedPtr<FJsonValue>>* KfArray = nullptr;
	if (!RootObj->TryGetArrayField(TEXT("camera_keyframes"), KfArray) || !KfArray || KfArray->Num() < 2)
	{
		return false;
	}

	TArray<FAerialCameraKeyframe> Loaded;
	Loaded.Reserve(KfArray->Num());
	for (const TSharedPtr<FJsonValue>& Val : *KfArray)
	{
		const TSharedPtr<FJsonObject> Obj = Val->AsObject();
		if (!Obj.IsValid()) { continue; }
		const TArray<TSharedPtr<FJsonValue>>* PosArr = nullptr;
		const TArray<TSharedPtr<FJsonValue>>* LookArr = nullptr;
		if (!Obj->TryGetArrayField(TEXT("pos_m"), PosArr) || !PosArr || PosArr->Num() < 3) { continue; }
		if (!Obj->TryGetArrayField(TEXT("look_m"), LookArr) || !LookArr || LookArr->Num() < 3) { continue; }

		FAerialCameraKeyframe Kf;
		Kf.TimeS = static_cast<float>(Obj->GetNumberField(TEXT("t_s")));
		Kf.PositionWorldCm = FVector((*PosArr)[0]->AsNumber(), (*PosArr)[1]->AsNumber(), (*PosArr)[2]->AsNumber()) * 100.0;
		Kf.LookAtWorldCm = FVector((*LookArr)[0]->AsNumber(), (*LookArr)[1]->AsNumber(), (*LookArr)[2]->AsNumber()) * 100.0;
		Kf.FovDeg = static_cast<float>(Obj->GetNumberField(TEXT("fov_deg")));
		Kf.Step = StepFromIndex(static_cast<int32>(Obj->GetNumberField(TEXT("step"))));
		Loaded.Add(Kf);
	}

	if (Loaded.Num() >= 2)
	{
		Keyframes = MoveTemp(Loaded);
		return true;
	}
	return false;
}

FVector AAerialLaunchDirector::EvalCatmullRom(const FVector& P0, const FVector& P1, const FVector& P2, const FVector& P3, float U)
{
	const float U2 = U * U;
	const float U3 = U2 * U;
	return 0.5 * (
		(2.0 * P1) +
		(-P0 + P2) * U +
		(2.0 * P0 - 5.0 * P1 + 4.0 * P2 - P3) * U2 +
		(-P0 + 3.0 * P1 - 3.0 * P2 + P3) * U3);
}

FAerialCameraSample AAerialLaunchDirector::EvaluateAtTime(float TimeS) const
{
	FAerialCameraSample Sample;
	const float ClampedT = FMath::Clamp(TimeS, 0.0f, TotalDurationS);
	Sample.TimeS = ClampedT;
	Sample.Step = StepForTime(ClampedT, Sample.StepProgress);

	if (Keyframes.Num() >= 2)
	{
		int32 Seg = 0;
		for (int32 i = 0; i < Keyframes.Num() - 1; ++i)
		{
			if (ClampedT >= Keyframes[i].TimeS && ClampedT <= Keyframes[i + 1].TimeS)
			{
				Seg = i;
				break;
			}
			if (ClampedT > Keyframes[i + 1].TimeS)
			{
				Seg = i;
			}
		}
		const int32 I0 = FMath::Max(0, Seg - 1);
		const int32 I1 = Seg;
		const int32 I2 = FMath::Min(Keyframes.Num() - 1, Seg + 1);
		const int32 I3 = FMath::Min(Keyframes.Num() - 1, Seg + 2);
		const float Span = FMath::Max(0.001f, Keyframes[I2].TimeS - Keyframes[I1].TimeS);
		const float U = FMath::Clamp((ClampedT - Keyframes[I1].TimeS) / Span, 0.0f, 1.0f);

		Sample.CameraWorldCm = EvalCatmullRom(Keyframes[I0].PositionWorldCm, Keyframes[I1].PositionWorldCm, Keyframes[I2].PositionWorldCm, Keyframes[I3].PositionWorldCm, U);
		Sample.LookAtWorldCm = EvalCatmullRom(Keyframes[I0].LookAtWorldCm, Keyframes[I1].LookAtWorldCm, Keyframes[I2].LookAtWorldCm, Keyframes[I3].LookAtWorldCm, U);
		Sample.FovDeg = FMath::Lerp(Keyframes[I1].FovDeg, Keyframes[I2].FovDeg, U);
	}

	// Plume & deluge intensities grounded in #26 SpaceX Flight 10/13/14 reference frames
	if (Sample.Step == EAerialSequenceStep::BoosterStaticFire)
	{
		const float Burn = FMath::Sin(Sample.StepProgress * PI);
		Sample.PlumeIntensity = FMath::Clamp(Burn * 1.15f, 0.0f, 1.0f);
		Sample.DelugeIntensity = FMath::Clamp(0.35f + 0.65f * Burn, 0.0f, 1.0f);
	}
	else if (Sample.Step == EAerialSequenceStep::FullStackLaunch)
	{
		Sample.PlumeIntensity = 1.0f;
		Sample.DelugeIntensity = FMath::Clamp(1.0f - Sample.StepProgress * 0.55f, 0.0f, 1.0f);
	}
	else if (Sample.Step == EAerialSequenceStep::BoosterOceanSplashdown)
	{
		Sample.PlumeIntensity = (ClampedT < 21.4f) ? FMath::Clamp(1.0f - (21.4f - ClampedT) * 0.15f, 0.35f, 0.85f) : 0.0f;
		Sample.OceanSplashdown.bActive = true;
		Sample.OceanSplashdown.SplashdownWorldCm = FVector(135000.0, -18000.0, 0.0);
		if (ClampedT >= 21.2f)
		{
			const float Post = FMath::Clamp((ClampedT - 21.2f) / 1.8f, 0.0f, 1.0f);
			Sample.OceanSplashdown.ImpactProgress = Post;
			Sample.OceanSplashdown.SprayAlpha = FMath::Sin(Post * PI);
			Sample.OceanSplashdown.FoamRingRadiusM = 10.0f + 58.0f * Post;
		}
	}
	else if (Sample.Step == EAerialSequenceStep::ShipPlasmaReentryAndCatch)
	{
		if (ClampedT < 26.2f)
		{
			const float PeakDist = FMath::Abs(ClampedT - 24.4f);
			const float PlasmaAlpha = FMath::Clamp(1.0f - PeakDist / 1.8f, 0.0f, 1.0f);
			Sample.PlasmaSheath.Intensity = PlasmaAlpha;
			Sample.PlasmaSheath.State = (ClampedT <= 25.0f) ? EPlasmaSheathState::PeakIonization : EPlasmaSheathState::Cooling;
		}
		else
		{
			Sample.PlasmaSheath.State = EPlasmaSheathState::Extinguished;
			Sample.PlasmaSheath.Intensity = 0.0f;
			// Ship landing burn during flip and Tower B chopstick catch
			Sample.PlumeIntensity = (ClampedT < 27.6f) ? FMath::Clamp(1.0f - (ClampedT - 26.2f) / 1.6f, 0.25f, 0.9f) : 0.0f;
		}
	}

	return Sample;
}

void AAerialLaunchDirector::ApplyAtTime(float TimeS)
{
	CurrentTimeS = FMath::Clamp(TimeS, 0.0f, TotalDurationS);
	LastSample = EvaluateAtTime(CurrentTimeS);

	if (AerialCamera)
	{
		const FRotator LookRot = (LastSample.LookAtWorldCm - LastSample.CameraWorldCm).Rotation();
		SetActorLocationAndRotation(LastSample.CameraWorldCm, LookRot);
		const float HalfFovRad = FMath::DegreesToRadians(FMath::Clamp(LastSample.FovDeg, 20.0f, 90.0f) * 0.5f);
		AerialCamera->CurrentFocalLength = (AerialCamera->Filmback.SensorWidth * 0.5f) / FMath::Tan(HalfFovRad);
		AerialCamera->FocusSettings.ManualFocusDistance = static_cast<float>(FVector::Dist(LastSample.CameraWorldCm, LastSample.LookAtWorldCm));
	}

	if (AProductionSiteProp* Prod = ProductionSite.Get())
	{
		const int32 ProdStage = (LastSample.Step == EAerialSequenceStep::RolloutTransport)
			? (LastSample.StepProgress < 0.5f ? 1 : 2)
			: 2;
		Prod->SetRolloutStage(ProdStage);
	}

	if (ARolloutTransportActor* Rollout = RolloutTransport.Get())
	{
		if (LastSample.Step == EAerialSequenceStep::RolloutTransport)
		{
			const float BoosterP = FMath::Clamp(LastSample.StepProgress * 1.15f, 0.0f, 1.0f);
			const float ShipP = FMath::Clamp((LastSample.StepProgress - 0.12f) * 1.15f, 0.0f, 1.0f);
			Rollout->SetRolloutProgress(ERolloutVehicleKind::Booster, BoosterP);
			Rollout->SetRolloutProgress(ERolloutVehicleKind::Ship, ShipP);
		}
		else
		{
			Rollout->SetRolloutProgress(ERolloutVehicleKind::Booster, 1.0f);
			Rollout->SetRolloutProgress(ERolloutVehicleKind::Ship, 1.0f);
		}
	}

	if (ATowerKitActor* Tower = TargetTower.Get())
	{
		switch (LastSample.Step)
		{
		case EAerialSequenceStep::RolloutTransport:
			Tower->SetPadOperationStage(EPadOperationStage::Idle);
			Tower->SetDelugeOverride(false, 0.0f);
			break;
		case EAerialSequenceStep::BoosterLift:
			Tower->SetPadOperationStage(EPadOperationStage::BoosterLift);
			Tower->SetDelugeOverride(false, 0.0f);
			break;
		case EAerialSequenceStep::BoosterStaticFire:
			Tower->SetPadOperationStage(EPadOperationStage::StaticFire);
			Tower->SetDelugeOverride(true, LastSample.DelugeIntensity);
			break;
		case EAerialSequenceStep::ShipStacking:
			Tower->SetPadOperationStage(EPadOperationStage::ShipStacking);
			Tower->SetDelugeOverride(false, 0.0f);
			break;
		case EAerialSequenceStep::FullStackLaunch:
			Tower->SetPadOperationStage(EPadOperationStage::Launch);
			Tower->SetDelugeOverride(true, LastSample.DelugeIntensity);
			break;
		case EAerialSequenceStep::BoosterOceanSplashdown:
			Tower->SetPadOperationStage(EPadOperationStage::Idle);
			Tower->SetDelugeOverride(false, 0.0f);
			break;
		case EAerialSequenceStep::ShipPlasmaReentryAndCatch:
			Tower->SetPadOperationStage(EPadOperationStage::ShipCatch);
			Tower->SetDelugeOverride(false, 0.0f);
			break;
		}
	}
}

void AAerialLaunchDirector::PlaySequence()
{
	bPlaying = true;
	CurrentTimeS = 0.0f;
	ApplyAtTime(0.0f);
}

void AAerialLaunchDirector::StopSequence()
{
	bPlaying = false;
}

void AAerialLaunchDirector::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!bPlaying) { return; }
	CurrentTimeS += DeltaSeconds;
	if (CurrentTimeS >= TotalDurationS)
	{
		ApplyAtTime(TotalDurationS);
		bPlaying = false;
		return;
	}
	ApplyAtTime(CurrentTimeS);
}
