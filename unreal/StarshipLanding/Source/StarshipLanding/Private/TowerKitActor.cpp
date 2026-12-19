#include "TowerKitActor.h"
#include "FlightCore/FlightCore.h"
#include "StarshipLanding.h"
#include "StarshipPawn.h"
#include "EngineUtils.h"
#include "Components/HierarchicalInstancedStaticMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "NiagaraComponent.h"
#include "NiagaraSystem.h"
#include "UObject/ConstructorHelpers.h"

namespace TowerKitPrivate
{
	// FAA EA & Flight 14 slow-mo deluge timing (kit_dims.json -> deluge):
	// 17% pre-ignition water ramp (~4.0 s), 75% launch/static-fire peak, 8% post-liftoff cooldown (~5.0 s).
	constexpr float DelugePreIgnitionRampRate = 1.0f / 4.0f;
	constexpr float DelugePostLiftoffTailS = 5.0f;
	constexpr double DelugeActiveAltitudeM = 120.0;
	constexpr double DelugePadProximityCm = 15000.0;

	UStaticMesh* LoadKitMesh(const TCHAR* Name)
	{
		const FString Path = FString::Printf(TEXT("/Game/EnvKit/%s.%s"), Name, Name);
		return LoadObject<UStaticMesh>(nullptr, *Path);
	}

	bool IsPadB(const FString& Variant)
	{
		return Variant.Contains(TEXT("t2")) || Variant.Contains(TEXT("olm2"))
			|| Variant.Contains(TEXT("lc39a")) || Variant.Contains(TEXT("slc37"))
			|| Variant.Contains(TEXT("generic"));
	}

	bool IsCatchOnly(const FString& Variant)
	{
		return Variant.Contains(TEXT("catch_only"));
	}

	bool IsConstructionState(const FString& Variant)
	{
		return Variant.Contains(TEXT("slc37a")) || Variant.Contains(TEXT("construction"));
	}

	const TCHAR* ResolveMountMeshName(const FString& InMountVariant)
	{
		if (InMountVariant.Contains(TEXT("lc39a"))) { return TEXT("SM_OLM_LC39A"); }
		if (InMountVariant.Contains(TEXT("slc37a")) || InMountVariant.Contains(TEXT("construction"))) { return TEXT("SM_OLM_SLC37A"); }
		if (InMountVariant.Contains(TEXT("catch_only"))) { return TEXT("SM_Pad_CatchOnly"); }
		if (InMountVariant.Contains(TEXT("generic"))) { return TEXT("SM_OLM_Generic"); }
		return IsPadB(InMountVariant) ? TEXT("SM_OLM_PadB") : TEXT("SM_OLM_PadA");
	}

	int32 ResolveSectionCount(const FString& InTowerVariant)
	{
		if (IsCatchOnly(InTowerVariant)) { return 7; }
		if (InTowerVariant.Contains(TEXT("generic_launch"))) { return 8; }
		return 9;
	}
}

ATowerKitActor::ATowerKitActor()
{
	PrimaryActorTick.bCanEverTick = true;
	DelugeSystemPath = FSoftObjectPath(TEXT("/Game/FX/NS_DelugeSteam.NS_DelugeSteam"));

	Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	SetRootComponent(Root);

	TrussSections = CreateDefaultSubobject<UHierarchicalInstancedStaticMeshComponent>(TEXT("TrussSections"));
	TrussSections->SetupAttachment(Root);

	CrownAndMast = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("CrownAndMast"));
	CrownAndMast->SetupAttachment(Root);

	CarriageRails = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("CarriageRails"));
	CarriageRails->SetupAttachment(Root);

	ElevatorShaft = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("ElevatorShaft"));
	ElevatorShaft->SetupAttachment(Root);

	MountStructure = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("MountStructure"));
	MountStructure->SetupAttachment(Root);

	PadStructures = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("PadStructures"));
	PadStructures->SetupAttachment(MountStructure);

	Carriage = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Carriage"));
	Carriage->SetupAttachment(Root);
	Carriage->SetMobility(EComponentMobility::Movable);

	ArmLeft = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("ArmLeft"));
	ArmLeft->SetupAttachment(Carriage);
	ArmLeft->SetMobility(EComponentMobility::Movable);

	ArmRight = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("ArmRight"));
	ArmRight->SetupAttachment(Carriage);
	ArmRight->SetMobility(EComponentMobility::Movable);

	ShipQDArm = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("ShipQDArm"));
	ShipQDArm->SetupAttachment(Root);
	ShipQDArm->SetMobility(EComponentMobility::Movable);

	ElevatorCar = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("ElevatorCar"));
	ElevatorCar->SetupAttachment(Root);
	ElevatorCar->SetMobility(EComponentMobility::Movable);

	static ConstructorHelpers::FObjectFinder<UStaticMesh> Cone(TEXT("/Engine/BasicShapes/Cone.Cone"));
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Sphere(TEXT("/Engine/BasicShapes/Sphere.Sphere"));

	DelugeWaterSpray = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("DelugeWaterSpray"));
	DelugeWaterSpray->SetupAttachment(MountStructure);
	DelugeWaterSpray->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	DelugeWaterSpray->SetCastShadow(false);
	if (Cone.Succeeded()) { DelugeWaterSpray->SetStaticMesh(Cone.Object); }
	DelugeWaterSpray->SetVisibility(false);

	DelugeSteamNorth = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("DelugeSteamNorth"));
	DelugeSteamNorth->SetupAttachment(MountStructure);
	DelugeSteamNorth->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	DelugeSteamNorth->SetCastShadow(false);
	if (Sphere.Succeeded()) { DelugeSteamNorth->SetStaticMesh(Sphere.Object); }
	DelugeSteamNorth->SetVisibility(false);

	DelugeSteamSouth = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("DelugeSteamSouth"));
	DelugeSteamSouth->SetupAttachment(MountStructure);
	DelugeSteamSouth->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	DelugeSteamSouth->SetCastShadow(false);
	if (Sphere.Succeeded()) { DelugeSteamSouth->SetStaticMesh(Sphere.Object); }
	DelugeSteamSouth->SetVisibility(false);

	DelugeNiagara = CreateDefaultSubobject<UNiagaraComponent>(TEXT("DelugeNiagara"));
	DelugeNiagara->SetupAttachment(MountStructure);
	DelugeNiagara->SetAutoActivate(false);
}

bool ATowerKitActor::HasTowerKit(const FString& InVariant)
{
	using namespace TowerKitPrivate;
	if (InVariant.IsEmpty()) { return false; }
	const bool bT2 = IsPadB(InVariant);
	return LoadKitMesh(TEXT("SM_TrussSection")) != nullptr
		&& LoadKitMesh(TEXT("SM_TowerCrown")) != nullptr
		&& LoadKitMesh(TEXT("SM_CarriageRails")) != nullptr
		&& LoadKitMesh(TEXT("SM_ElevatorShaft")) != nullptr
		&& LoadKitMesh(TEXT("SM_Carriage")) != nullptr
		&& LoadKitMesh(bT2 ? TEXT("SM_Chopstick_T2_L") : TEXT("SM_Chopstick_T1_L")) != nullptr
		&& LoadKitMesh(bT2 ? TEXT("SM_Chopstick_T2_R") : TEXT("SM_Chopstick_T1_R")) != nullptr
		&& LoadKitMesh(bT2 ? TEXT("SM_ShipQD_T2") : TEXT("SM_ShipQD_T1")) != nullptr;
}

bool ATowerKitActor::HasMountKit(const FString& InVariant)
{
	using namespace TowerKitPrivate;
	if (InVariant.IsEmpty()) { return false; }
	if (LoadKitMesh(ResolveMountMeshName(InVariant)) != nullptr) { return true; }
	const bool bT2 = IsPadB(InVariant);
	return LoadKitMesh(bT2 ? TEXT("SM_OLM_PadB") : TEXT("SM_OLM_PadA")) != nullptr;
}

void ATowerKitActor::SetForcedLodLevel(int32 ForcedLodModel)
{
	UStaticMeshComponent* Comps[] = {
		TrussSections, CrownAndMast, CarriageRails, ElevatorShaft,
		MountStructure, PadStructures, Carriage, ArmLeft, ArmRight, ShipQDArm, ElevatorCar
	};
	for (UStaticMeshComponent* Comp : Comps)
	{
		if (Comp) { Comp->SetForcedLodModel(ForcedLodModel); }
	}
}

void ATowerKitActor::SetDelugeOverride(bool bActive, float Intensity)
{
	bDelugeOverride = bActive;
	DelugeOverrideIntensity = FMath::Clamp(Intensity, 0.f, 1.f);
}

void ATowerKitActor::SetPadOperationStage(EPadOperationStage Stage)
{
	// Coordinates aligned with kit_dims.json (Pad 1 deck 21.8 m, Pad 2 deck 18.0 m, booster 71 m, ship 52 m, rail 18..132 m).
	const bool bT2 = TowerKitPrivate::IsPadB(TowerVariant);
	const float DeckZ = bT2 ? 18.0f : 21.8f;
	float TargetCarriageM = static_cast<float>(FlightCore::ChopstickAltitudeM);
	float TargetArmDeg = ArmOpenAngleDeg;
	float TargetQdAlpha = 1.f; // 1 = retracted, 0 = engaged
	bool bDelugeOn = false;
	float DelugeLevel = 0.f;

	switch (Stage)
	{
	case EPadOperationStage::BoosterLift:
		TargetCarriageM = DeckZ + 66.0f; // OLM deck + ~66 m Super Heavy catch pins
		TargetArmDeg = 3.5f;
		TargetQdAlpha = 1.f;
		break;
	case EPadOperationStage::StaticFire:
		TargetCarriageM = DeckZ + 56.2f; // parked clear below forward booster pins
		TargetArmDeg = 18.0f;
		TargetQdAlpha = 1.f;
		bDelugeOn = true;
		DelugeLevel = 0.85f;
		break;
	case EPadOperationStage::ShipStacking:
		TargetCarriageM = DeckZ + 71.0f + 38.0f; // OLM deck + 71 m booster + ~38 m ship lift pins (<= 132 m rail max)
		TargetArmDeg = 3.5f;
		TargetQdAlpha = 0.f; // Ship QD engaged once stacked
		break;
	case EPadOperationStage::Launch:
		TargetCarriageM = DeckZ + 60.2f;
		TargetArmDeg = ArmOpenAngleDeg;
		TargetQdAlpha = 0.85f;
		bDelugeOn = true;
		DelugeLevel = 1.0f;
		break;
	case EPadOperationStage::ShipCatch:
		TargetCarriageM = static_cast<float>(FlightCore::ChopstickAltitudeM);
		TargetArmDeg = bShipCatch ? 3.5f : ArmOpenAngleDeg;
		TargetQdAlpha = 1.f;
		break;
	case EPadOperationStage::Idle:
	default:
		break;
	}

	CarriageZCm = TargetCarriageM * 100.f;
	ArmCurrentAngleDeg = TargetArmDeg;
	QdRetractAlpha = TargetQdAlpha;
	if (Carriage)  { Carriage->SetRelativeLocation(FVector(0.0, 0.0, CarriageZCm)); }
	if (ArmLeft)   { ArmLeft->SetRelativeRotation(FRotator(0.f, -ArmCurrentAngleDeg, 0.f)); }
	if (ArmRight)  { ArmRight->SetRelativeRotation(FRotator(0.f, +ArmCurrentAngleDeg, 0.f)); }
	if (ShipQDArm) { ShipQDArm->SetRelativeRotation(FRotator(0.f, 75.f * QdRetractAlpha, 0.f)); }
	SetDelugeOverride(bDelugeOn, DelugeLevel);
}

void ATowerKitActor::Configure(const FString& InTowerVariant, const FString& InMountVariant, float HeightM, const FVector& PadWorldCm, bool bInShipCatch)
{
	using namespace TowerKitPrivate;
	TowerVariant = InTowerVariant;
	MountVariant = InMountVariant;
	TowerHeightM = HeightM > 10.f ? HeightM : 144.5f;
	bShipCatch = bInShipCatch;
	PadWorldPosCm = PadWorldCm;

	const bool bT2 = IsPadB(TowerVariant);
	bHasDeluge = HasMountKit(MountVariant);
	FVector ToPad = PadWorldCm - GetActorLocation();
	ToPad.Z = 0.0;
	const double PadDistCm = ToPad.Size();
	if (!ToPad.IsNearlyZero()) { SetActorRotation(ToPad.Rotation()); }

	// Stack 9 truss sections via HISM scaled in Z to match exact OSM tower height.
	constexpr int32 SectionCount = 9;
	if (UStaticMesh* SecMesh = LoadKitMesh(TEXT("SM_TrussSection")))
	{
		TrussSections->SetStaticMesh(SecMesh);
		const FBox Bounds = SecMesh->GetBoundingBox();
		const double MeshH = FMath::Max(1.0, Bounds.Max.Z - Bounds.Min.Z);
		const double TargetSecCm = (TowerHeightM * 100.0) / SectionCount;
		const double ScaleZ = TargetSecCm / MeshH;
		for (int32 I = 0; I < SectionCount; ++I)
		{
			TrussSections->AddInstance(FTransform(FRotator::ZeroRotator, FVector(0.0, 0.0, I * TargetSecCm), FVector(1.0, 1.0, ScaleZ)));
		}
	}

	if (UStaticMesh* Crown = LoadKitMesh(TEXT("SM_TowerCrown")))
	{
		CrownAndMast->SetStaticMesh(Crown);
		CrownAndMast->SetRelativeLocation(FVector(0.0, 0.0, TowerHeightM * 100.0));
	}
	if (UStaticMesh* Rails = LoadKitMesh(TEXT("SM_CarriageRails")))
	{
		CarriageRails->SetStaticMesh(Rails);
	}
	if (UStaticMesh* Shaft = LoadKitMesh(TEXT("SM_ElevatorShaft")))
	{
		ElevatorShaft->SetStaticMesh(Shaft);
	}

	CarriageZCm = static_cast<float>(FlightCore::ChopstickAltitudeM * 100.0);
	if (UStaticMesh* CarMesh = LoadKitMesh(TEXT("SM_Carriage")))
	{
		Carriage->SetStaticMesh(CarMesh);
		Carriage->SetRelativeLocation(FVector(0.0, 0.0, CarriageZCm));
	}
	// Pivot each chopstick at its carriage hinge (+6.4 m / -6.4 m Y, +6.4 m X on pad-facing side)
	constexpr double PivotXCm = 640.0;
	constexpr double PivotYCm = 640.0;
	const TCHAR* LeftArmName = IsCatchOnly(TowerVariant) ? TEXT("SM_Chopstick_CatchOnly_L") : (bT2 ? TEXT("SM_Chopstick_T2_L") : TEXT("SM_Chopstick_T1_L"));
	if (UStaticMesh* LeftMesh = LoadKitMesh(LeftArmName) ? LoadKitMesh(LeftArmName) : LoadKitMesh(TEXT("SM_Chopstick_T2_L")))
	{
		ArmLeft->SetStaticMesh(LeftMesh);
		ArmLeft->SetRelativeLocation(FVector(PivotXCm, -PivotYCm, 0.0));
		ArmLeft->SetRelativeRotation(FRotator(0.f, -ArmOpenAngleDeg, 0.f));
	}
	const TCHAR* RightArmName = IsCatchOnly(TowerVariant) ? TEXT("SM_Chopstick_CatchOnly_R") : (bT2 ? TEXT("SM_Chopstick_T2_R") : TEXT("SM_Chopstick_T1_R"));
	if (UStaticMesh* RightMesh = LoadKitMesh(RightArmName) ? LoadKitMesh(RightArmName) : LoadKitMesh(TEXT("SM_Chopstick_T2_R")))
	{
		ArmRight->SetStaticMesh(RightMesh);
		ArmRight->SetRelativeLocation(FVector(PivotXCm, +PivotYCm, 0.0));
		ArmRight->SetRelativeRotation(FRotator(0.f, +ArmOpenAngleDeg, 0.f));
	}
	const bool bHasShipQd = !IsCatchOnly(TowerVariant) && !IsConstructionState(TowerVariant);
	if (bHasShipQd)
	if (UStaticMesh* QdMesh = LoadKitMesh(bT2 ? TEXT("SM_ShipQD_T2") : TEXT("SM_ShipQD_T1")))
	{
		ShipQDArm->SetStaticMesh(QdMesh);
		ShipQDArm->SetRelativeLocation(FVector(600.0, 520.0, 8110.0));
		// Retracted by default during terminal descent
		ShipQDArm->SetRelativeRotation(FRotator(0.f, 75.f * QdRetractAlpha, 0.f));
	}
	if (UStaticMesh* Car = LoadKitMesh(TEXT("SM_ElevatorCar")))
	{
		ElevatorCar->SetStaticMesh(Car);
		ElevatorCar->SetRelativeLocation(FVector(0.0, 0.0, 1200.0));
	}

	if (HasMountKit(MountVariant))
	{
		UStaticMesh* Olm = LoadKitMesh(ResolveMountMeshName(MountVariant));
		if (!Olm) { Olm = LoadKitMesh(bT2 ? TEXT("SM_OLM_PadB") : TEXT("SM_OLM_PadA")); }
		if (Olm)
		{
			MountStructure->SetStaticMesh(Olm);
			MountStructure->SetRelativeLocation(FVector(PadDistCm, 0.0, 0.0));
		}
		if (PadStructures)
		{
			if (UStaticMesh* PadStructs = LoadKitMesh(bT2 ? TEXT("SM_Pad2_Structures") : TEXT("SM_Pad1_Structures")))
			{
				PadStructures->SetStaticMesh(PadStructs);
			}
		}
	}

	if (bHasDeluge)
	{
		if (UMaterialInterface* DustMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Materials/M_ExhaustDust.M_ExhaustDust")))
		{
			DelugeWaterMid = UMaterialInstanceDynamic::Create(DustMat, this);
			DelugeWaterMid->SetVectorParameterValue(TEXT("DustColor"), FLinearColor(0.82f, 0.90f, 0.98f, 1.f));
			DelugeWaterSpray->SetMaterial(0, DelugeWaterMid);

			DelugeSteamMid = UMaterialInstanceDynamic::Create(DustMat, this);
			DelugeSteamMid->SetVectorParameterValue(TEXT("DustColor"), FLinearColor(0.95f, 0.94f, 0.92f, 1.f));
			DelugeSteamNorth->SetMaterial(0, DelugeSteamMid);
			DelugeSteamSouth->SetMaterial(0, DelugeSteamMid);
		}
		if (UNiagaraSystem* DelugeSys = Cast<UNiagaraSystem>(DelugeSystemPath.TryLoad()))
		{
			DelugeNiagara->SetAsset(DelugeSys);
		}
	}

	UE_LOG(LogStarship, Log, TEXT("TowerKitActor configured: tower=%s mount=%s height=%.1fm padDist=%.1fm deluge=%d"),
		*TowerVariant, *MountVariant, TowerHeightM, PadDistCm / 100.0, bHasDeluge ? 1 : 0);
}

void ATowerKitActor::UpdateDelugeEffects(float DeltaSeconds, const AStarshipPawn* Pawn)
{
	using namespace TowerKitPrivate;
	if (!bHasDeluge) { return; }

	float TargetWater = 0.f;
	float TargetSteam = 0.f;
	float SimTime = static_cast<float>(GetWorld() ? GetWorld()->GetTimeSeconds() : 0.0);

	if (bDelugeOverride)
	{
		TargetWater = DelugeOverrideIntensity;
		TargetSteam = DelugeOverrideIntensity;
		DelugeTailTimerS = DelugePostLiftoffTailS;
	}
	else if (const FlightCore::FFlightSession* Session = Pawn ? Pawn->GetSession() : nullptr)
	{
		const FlightCore::FScenario& Sc = Session->GetScenario();
		const FlightCore::FState& St = Session->GetState();
		const FlightCore::FKinematics Kin = FlightCore::ComputeKinematics(St, Sc.Vehicle.Height);
		const FlightCore::FStepInfo& Step = Session->GetLastStep();
		const std::string& Phase = Session->GetPhase();
		SimTime = static_cast<float>(Session->GetTime());

		const FVector VehCm(Kin.Base.X * 100.0, Kin.Base.Z * 100.0, 0.0);
		const bool bNearPad = FVector::Dist2D(VehCm, PadWorldPosCm) <= DelugePadProximityCm;
		const bool bLowAlt = Kin.Base.Y < DelugeActiveAltitudeM && Kin.Base.Y > -5.0;
		const FlightCore::FLaunchPadState& PadState = Session->GetPadState();
		const bool bPreIgnitionPhase = (Phase == "pre_ignition" || Phase == "deluge_ramp");
		const bool bStaticFireOrLaunch = (Phase == "static_fire" || Phase == "ignition" || Phase == "liftoff" || Phase == "launch" || Phase == "ascent");
		const bool bFiring = Step.Engines > 0 && Session->GetOutcome() == FlightCore::EOutcome::Flying;

		if (bNearPad && PadState.bDelugeActive)
		{
			const float Intensity = FMath::Clamp(static_cast<float>(PadState.DelugeIntensity), 0.2f, 1.0f);
			TargetWater = Intensity;
			TargetSteam = FMath::Clamp(Intensity * (bFiring ? 1.0f : 0.55f), 0.20f, 1.0f);
			DelugeTailTimerS = DelugePostLiftoffTailS;
		}
		else if (bNearPad && bLowAlt && (bPreIgnitionPhase || bStaticFireOrLaunch || bFiring))
		{
			const float Prox = FMath::Clamp(static_cast<float>(1.0 - Kin.Base.Y / DelugeActiveAltitudeM), 0.f, 1.f);
			const float Throttle = bFiring ? static_cast<float>(Step.Throttle) : 0.f;
			TargetWater = bPreIgnitionPhase ? 0.65f : FMath::Max(0.45f, Prox * FMath::Max(0.55f, Throttle));
			TargetSteam = bFiring ? FMath::Clamp(Prox * Throttle * FMath::Sqrt(static_cast<float>(Step.Engines) / 9.0f), 0.15f, 1.0f) : 0.12f;
			DelugeTailTimerS = DelugePostLiftoffTailS;
		}
		else if (DelugeTailTimerS > 0.f)
		{
			DelugeTailTimerS = FMath::Max(0.f, DelugeTailTimerS - DeltaSeconds);
			const float TailFrac = DelugeTailTimerS / DelugePostLiftoffTailS;
			TargetWater = 0.35f * TailFrac;
			TargetSteam = 0.45f * TailFrac;
		}
	}

	const float WaterRate = TargetWater > DelugeWaterAlpha ? DelugePreIgnitionRampRate * 2.5f : 0.6f;
	DelugeWaterAlpha = FMath::FInterpTo(DelugeWaterAlpha, TargetWater, DeltaSeconds, WaterRate);
	DelugeSteamAlpha = FMath::FInterpTo(DelugeSteamAlpha, TargetSteam, DeltaSeconds, 2.2f);

	const bool bShowWater = DelugeWaterAlpha > 0.02f;
	const bool bShowSteam = DelugeSteamAlpha > 0.02f;

	if (DelugeWaterSpray)
	{
		DelugeWaterSpray->SetVisibility(bShowWater);
		if (bShowWater)
		{
			const float Pulse = 1.0f + 0.06f * FMath::Sin(SimTime * 23.0f);
			const float RadM = (7.5f + 5.0f * DelugeWaterAlpha) * Pulse;
			const float HtM = 8.0f + 8.5f * DelugeWaterAlpha;
			DelugeWaterSpray->SetRelativeLocation(FVector(0.0, 0.0, 850.0));
			DelugeWaterSpray->SetRelativeScale3D(FVector(RadM, RadM, HtM));
			if (DelugeWaterMid)
			{
				DelugeWaterMid->SetScalarParameterValue(TEXT("Opacity"), 0.52f * DelugeWaterAlpha);
			}
		}
	}

	// Bilateral flame-trench steam plumes erupting out both +-Y trench mouths (Flight 14 slow-mo).
	auto UpdateSteamLobe = [&](UStaticMeshComponent* Lobe, float SignY)
	{
		if (!Lobe) { return; }
		Lobe->SetVisibility(bShowSteam);
		if (bShowSteam)
		{
			const float Billow = 1.0f + 0.08f * FMath::Sin(SimTime * 11.0f + SignY * 1.3f);
			const float ReachM = (22.0f + 46.0f * DelugeSteamAlpha) * Billow;
			const float WidthM = (16.0f + 26.0f * DelugeSteamAlpha) * Billow;
			const float HeightM = (10.0f + 22.0f * DelugeSteamAlpha) * Billow;
			Lobe->SetRelativeLocation(FVector(0.0, SignY * (1800.0 + 1900.0 * DelugeSteamAlpha), HeightM * 38.0));
			Lobe->SetRelativeScale3D(FVector(WidthM, ReachM, HeightM));
		}
	};
	UpdateSteamLobe(DelugeSteamNorth, -1.f);
	UpdateSteamLobe(DelugeSteamSouth, +1.f);
	if (DelugeSteamMid && bShowSteam)
	{
		DelugeSteamMid->SetScalarParameterValue(TEXT("Opacity"), 0.62f * DelugeSteamAlpha);
	}

	if (DelugeNiagara && DelugeNiagara->GetAsset())
	{
		if ((bShowWater || bShowSteam) && !DelugeNiagara->IsActive())
		{
			DelugeNiagara->Activate(true);
		}
		else if (!bShowWater && !bShowSteam && DelugeNiagara->IsActive())
		{
			DelugeNiagara->Deactivate();
		}
		DelugeNiagara->SetVariableFloat(TEXT("User.WaterIntensity"), DelugeWaterAlpha);
		DelugeNiagara->SetVariableFloat(TEXT("User.SteamIntensity"), DelugeSteamAlpha);
	}
}

void ATowerKitActor::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);

	if (!CachedPawn.IsValid())
	{
		TActorIterator<AStarshipPawn> It(GetWorld());
		if (It) { CachedPawn = *It; }
	}
	const AStarshipPawn* Pawn = CachedPawn.Get();
	UpdateDelugeEffects(DeltaSeconds, Pawn);

	const FlightCore::FFlightSession* Session = Pawn ? Pawn->GetSession() : nullptr;
	if (!Session) { return; }

	const FlightCore::FScenario& Sc = Session->GetScenario();
	if (!Sc.bCatch) { return; }

	// Only animate the tower serving the active target pad (within 150 m).
	const FVector TargetCm(Sc.TargetX * 100.0, Sc.TargetZ * 100.0, 0.0);
	if (FVector::Dist2D(TargetCm, PadWorldPosCm) > 15000.0) { return; }

	const FlightCore::FState& St = Session->GetState();
	const FlightCore::FKinematics Kin = FlightCore::ComputeKinematics(St, Sc.Vehicle.Height);
	const double BaseAltM = Kin.Base.Y;
	const double CatchAltM = FlightCore::ChopstickAltitudeM; // 100.0 m
	const double HAboveCatch = FMath::Max(0.0, BaseAltM - Sc.TargetBaseAlt);
	const FlightCore::EOutcome Outcome = Session->GetOutcome();
	const std::string& Phase = Session->GetPhase();

	// Carriage rises from 88 m standby during high descent to exact ChopstickAltitudeM (100 m) before catch.
	const float StandbyZCm = 8800.f;
	const float CatchZCm = static_cast<float>(CatchAltM * 100.0);
	const float LiftAlpha = FMath::Clamp(static_cast<float>((400.0 - HAboveCatch) / 260.0), 0.f, 1.f);
	const float TargetZCm = (Outcome == FlightCore::EOutcome::Catch || Phase == "catch")
		? CatchZCm
		: FMath::Lerp(StandbyZCm, CatchZCm, LiftAlpha);
	CarriageZCm = FMath::FInterpTo(CarriageZCm, TargetZCm, DeltaSeconds, 3.0f);
	if (Carriage)
	{
		Carriage->SetRelativeLocation(FVector(0.0, 0.0, CarriageZCm));
	}

	// Drive Ship/Booster QD arm swing-away directly from FlightCore::FLaunchPadState (#28).
	const FlightCore::FLaunchPadState& PadState = Session->GetPadState();
	if (ShipQDArm && Sc.MissionMode == FlightCore::EMissionMode::BoosterFullFlight)
	{
		const float TargetQdAlpha = FMath::Clamp(static_cast<float>(PadState.QdSwingAngleDeg / 75.0), 0.f, 1.f);
		QdRetractAlpha = FMath::FInterpTo(QdRetractAlpha, TargetQdAlpha, DeltaSeconds, 6.0f);
		ShipQDArm->SetRelativeRotation(FRotator(0.f, 75.f * QdRetractAlpha, 0.f));
	}

	// Chopsticks close smoothly during catch phase toward 3.5 deg closed angle; stay open on MissedChopsticks.
	constexpr float ClosedAngleDeg = 3.5f;
	float TargetAngleDeg = ArmOpenAngleDeg;
	if (Outcome == FlightCore::EOutcome::Catch || PadState.bArmsClosed)
	{
		TargetAngleDeg = ClosedAngleDeg;
	}
	else if (Outcome == FlightCore::EOutcome::MissedChopsticks)
	{
		TargetAngleDeg = ArmOpenAngleDeg;
	}
	else if (Sc.MissionMode == FlightCore::EMissionMode::BoosterFullFlight)
	{
		TargetAngleDeg = FMath::Lerp(ArmOpenAngleDeg, ClosedAngleDeg, FMath::Clamp(static_cast<float>(PadState.ChopstickArmClosure), 0.f, 1.f));
	}
	else if (Phase == "catch" || HAboveCatch < 45.0)
	{
		const float CloseAlpha = FMath::Clamp(static_cast<float>((45.0 - HAboveCatch) / 45.0), 0.f, 1.f);
		TargetAngleDeg = FMath::Lerp(ArmOpenAngleDeg, ClosedAngleDeg, CloseAlpha);
	}

	ArmCurrentAngleDeg = FMath::FInterpTo(ArmCurrentAngleDeg, TargetAngleDeg, DeltaSeconds, 4.5f);
	if (ArmLeft)  { ArmLeft->SetRelativeRotation(FRotator(0.f, -ArmCurrentAngleDeg, 0.f)); }
	if (ArmRight) { ArmRight->SetRelativeRotation(FRotator(0.f, +ArmCurrentAngleDeg, 0.f)); }

	if (Outcome == FlightCore::EOutcome::Catch && !bLoggedCatchPose)
	{
		bLoggedCatchPose = true;
		UE_LOG(LogStarship, Log, TEXT("TowerKitActor catch pose: variant=%s carriageZ=%.1fm armAngle=%.1fdeg"),
			*TowerVariant, CarriageZCm / 100.0f, ArmCurrentAngleDeg);
	}
}
