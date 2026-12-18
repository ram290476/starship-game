#include "RolloutTransportActor.h"
#include "LaunchSiteProps.h"
#include "TowerKitActor.h"
#include "Components/StaticMeshComponent.h"
#include "Materials/MaterialInterface.h"
#include "UObject/ConstructorHelpers.h"

namespace RolloutTransportPrivate
{
	// Cradle top elevation above ground in cm (matches kit_dims.json rollout_transport):
	// Booster: 1.50 m SPMT deck + 4.20 m BTS = 5.70 m (570 cm).
	// Ship:    1.50 m SPMT deck + 3.80 m STS = 5.30 m (530 cm).
	constexpr double BoosterCradleTopZCm = 570.0;
	constexpr double ShipCradleTopZCm = 530.0;

	// Production site staging & exit anchors in Starbase Pad A local metres (exact match to kit_dims.json & AProductionSiteProp).
	const FVector2D BoosterStartM(-3398.73, 1124.05);
	const FVector2D ShipStartM(-3438.73, 1044.05);
	const FVector2D GigabayExitM(-3356.73, 1218.05);

	// Exact OSM TX 4 / Boca Chica Blvd centerline (ways 140641138, 1436120304, 1436120303, 1488562833, 697324661).
	const FVector2D Tx4WaypointsM[] = {
		FVector2D(-3248.74, 1249.56),
		FVector2D(-3037.17, 1020.77),
		FVector2D(-3009.88,  990.07),
		FVector2D(-2940.80,  896.50),
		FVector2D(-2779.50,  663.60),
		FVector2D(-2751.90,  628.99),
		FVector2D(-2703.65,  582.90),
		FVector2D(-2665.40,  555.45),
		FVector2D(-2625.59,  532.09),
		FVector2D(-2571.03,  508.01),
		FVector2D(-2509.49,  489.41),
		FVector2D(-2181.27,  403.94),
		FVector2D(-1919.02,  351.92),
		FVector2D(-1844.22,  332.24),
		FVector2D(-1755.82,  304.32),
		FVector2D(-1288.75,  127.30),
		FVector2D(-1036.49,   39.09),
		FVector2D( -736.13,  -77.82),
		FVector2D( -672.21, -110.02),
		FVector2D( -521.06, -202.35),
		FVector2D( -483.66, -218.74),
		FVector2D( -439.41, -232.23),
	};

	// Exact OSM Launch Site turn-in service road (way/1286526317 -> way/904006523 fork).
	const FVector2D LaunchEntryWaypointsM[] = {
		FVector2D(-435.05, -224.78),
		FVector2D(-419.18, -197.99),
		FVector2D(-406.69, -178.62),
		FVector2D(-389.68, -158.37),
		FVector2D(-366.48, -141.04),
		FVector2D(-338.60, -124.06),
		FVector2D(-313.47, -111.00),
		FVector2D(-296.16, -103.56),
		FVector2D(-270.60,  -93.57),
	};

	// Exact OSM Pad B (OLP-2) rollout apron approach (way/904006526), ending 21.83 m from Tower B (within 29 m chopstick reach).
	const FVector2D PadBApproachM[] = {
		FVector2D(-275.11, -86.05),
		FVector2D(-283.68, -80.86),
		FVector2D(-292.98, -78.21),
		FVector2D(-303.86, -77.10),
		FVector2D(-315.15, -77.14),
		FVector2D(-324.68, -78.06),
		FVector2D(-349.73, -93.64),
	};

	// Exact OSM Pad A (OLP-1) rollout apron approach (way/904006523 -> way/853374480), ending 21.94 m from Tower A (within 29 m chopstick reach).
	const FVector2D PadAApproachM[] = {
		FVector2D(-247.91,  -91.93),
		FVector2D(-229.53, -102.66),
		FVector2D(-214.28, -107.54),
		FVector2D(-201.58, -105.40),
		FVector2D(-102.83,  -73.49),
		FVector2D( -84.42,  -64.77),
		FVector2D( -19.22,  -24.72),
	};

	FVector ToCm(const FVector2D& PtM)
	{
		return FVector(PtM.X * 100.0, PtM.Y * 100.0, 0.0);
	}
}

ARolloutTransportActor::ARolloutTransportActor()
{
	PrimaryActorTick.bCanEverTick = false;

	static ConstructorHelpers::FObjectFinder<UStaticMesh> Cube(TEXT("/Engine/BasicShapes/Cube.Cube"));

	Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	SetRootComponent(Root);

	CorridorMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("RolloutCorridorMesh"));
	CorridorMesh->SetupAttachment(Root);
	if (UStaticMesh* RoadKit = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/EnvKit/SM_RolloutCorridor_Starbase.SM_RolloutCorridor_Starbase")))
	{
		CorridorMesh->SetStaticMesh(RoadKit);
	}

	BoosterSpmtMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("BoosterSpmtMesh"));
	BoosterSpmtMesh->SetupAttachment(Root);
	if (UStaticMesh* BoosterKit = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/EnvKit/SM_SPMT_Booster.SM_SPMT_Booster")))
	{
		BoosterSpmtMesh->SetStaticMesh(BoosterKit);
	}
	else if (Cube.Succeeded())
	{
		BoosterSpmtMesh->SetStaticMesh(Cube.Object);
		BoosterSpmtMesh->SetRelativeScale3D(FVector(16.8, 12.8, 5.7));
	}

	ShipSpmtMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("ShipSpmtMesh"));
	ShipSpmtMesh->SetupAttachment(Root);
	if (UStaticMesh* ShipKit = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/EnvKit/SM_SPMT_Ship.SM_SPMT_Ship")))
	{
		ShipSpmtMesh->SetStaticMesh(ShipKit);
	}
	else if (Cube.Succeeded())
	{
		ShipSpmtMesh->SetStaticMesh(Cube.Object);
		ShipSpmtMesh->SetRelativeScale3D(FVector(14.0, 11.6, 5.3));
	}

	SetRolloutProgress(ERolloutVehicleKind::Booster, 0.0f);
	SetRolloutProgress(ERolloutVehicleKind::Ship, 0.0f);
}

void ARolloutTransportActor::Configure(AProductionSiteProp* InProductionSite, ATowerKitActor* InTargetTower, ERolloutTargetPad InTargetPad)
{
	ProductionSite = InProductionSite;
	TargetTower = InTargetTower;
	TargetPad = InTargetPad;
	SetRolloutProgress(ERolloutVehicleKind::Booster, BoosterProgress);
	SetRolloutProgress(ERolloutVehicleKind::Ship, ShipProgress);
}

void ARolloutTransportActor::BuildRouteWaypoints(ERolloutVehicleKind Vehicle, ERolloutTargetPad InTargetPad, TArray<FVector>& OutPointsCm) const
{
	using namespace RolloutTransportPrivate;
	OutPointsCm.Reset();
	OutPointsCm.Add(ToCm(Vehicle == ERolloutVehicleKind::Booster ? BoosterStartM : ShipStartM));
	OutPointsCm.Add(ToCm(GigabayExitM));
	for (const FVector2D& Pt : Tx4WaypointsM) { OutPointsCm.Add(ToCm(Pt)); }
	for (const FVector2D& Pt : LaunchEntryWaypointsM) { OutPointsCm.Add(ToCm(Pt)); }
	if (InTargetPad == ERolloutTargetPad::PadB)
	{
		for (const FVector2D& Pt : PadBApproachM) { OutPointsCm.Add(ToCm(Pt)); }
	}
	else
	{
		for (const FVector2D& Pt : PadAApproachM) { OutPointsCm.Add(ToCm(Pt)); }
	}
}

FTransform ARolloutTransportActor::EvaluateRolloutTransform(ERolloutVehicleKind Vehicle, float NormalizedProgress) const
{
	TArray<FVector> Pts;
	BuildRouteWaypoints(Vehicle, TargetPad, Pts);
	if (Pts.Num() < 2)
	{
		return GetActorTransform();
	}

	const float Clamped = FMath::Clamp(NormalizedProgress, 0.0f, 1.0f);
	TArray<double> CumDist;
	CumDist.SetNum(Pts.Num());
	CumDist[0] = 0.0;
	for (int32 i = 1; i < Pts.Num(); ++i)
	{
		CumDist[i] = CumDist[i - 1] + FVector::Dist2D(Pts[i - 1], Pts[i]);
	}
	const double TotalDist = CumDist.Last();
	const double TargetDist = static_cast<double>(Clamped) * TotalDist;

	int32 Seg = 0;
	for (int32 i = 1; i < Pts.Num(); ++i)
	{
		if (CumDist[i] >= TargetDist || i == Pts.Num() - 1)
		{
			Seg = i - 1;
			break;
		}
	}

	const double SegLen = FMath::Max(1.0, CumDist[Seg + 1] - CumDist[Seg]);
	const double Alpha = FMath::Clamp((TargetDist - CumDist[Seg]) / SegLen, 0.0, 1.0);
	const FVector LocalPos = FMath::Lerp(Pts[Seg], Pts[Seg + 1], Alpha);
	const FVector Dir = (Pts[Seg + 1] - Pts[Seg]).GetSafeNormal2D();
	const float YawDeg = FMath::RadiansToDegrees(FMath::Atan2(Dir.Y, Dir.X));

	const FTransform LocalXform(FRotator(0.0f, YawDeg, 0.0f), LocalPos);
	return LocalXform * GetActorTransform();
}

void ARolloutTransportActor::SetRolloutProgress(ERolloutVehicleKind Vehicle, float NormalizedProgress)
{
	const float Clamped = FMath::Clamp(NormalizedProgress, 0.0f, 1.0f);
	const FTransform WorldXform = EvaluateRolloutTransform(Vehicle, Clamped);

	if (Vehicle == ERolloutVehicleKind::Booster)
	{
		BoosterProgress = Clamped;
		if (BoosterSpmtMesh) { BoosterSpmtMesh->SetWorldTransform(WorldXform); }
	}
	else
	{
		ShipProgress = Clamped;
		if (ShipSpmtMesh) { ShipSpmtMesh->SetWorldTransform(WorldXform); }
	}

	// Keep AProductionSiteProp rollout stage synchronized for #43 sequence Step 1.
	if (ProductionSite.IsValid())
	{
		const int32 Stage = (ShipProgress > 0.0f) ? 2 : ((BoosterProgress > 0.0f) ? 1 : 0);
		ProductionSite->SetRolloutStage(Stage);
	}

	// Handoff to ATowerKitActor chopstick lift poses upon arrival at the pad lift zone.
	if (TargetTower.IsValid() && Clamped >= 0.999f)
	{
		TargetTower->SetPadOperationStage(
			Vehicle == ERolloutVehicleKind::Booster ? EPadOperationStage::BoosterLift : EPadOperationStage::ShipStacking);
	}
}

FVector ARolloutTransportActor::GetVehicleWorldCm(ERolloutVehicleKind Vehicle) const
{
	const float Progress = (Vehicle == ERolloutVehicleKind::Booster) ? BoosterProgress : ShipProgress;
	const double TopZ = (Vehicle == ERolloutVehicleKind::Booster)
		? RolloutTransportPrivate::BoosterCradleTopZCm
		: RolloutTransportPrivate::ShipCradleTopZCm;
	return EvaluateRolloutTransform(Vehicle, Progress).GetLocation() + FVector(0.0, 0.0, TopZ);
}

FVector ARolloutTransportActor::GetPadLiftZoneWorldCm(ERolloutTargetPad InTargetPad) const
{
	using namespace RolloutTransportPrivate;
	const FVector2D EndM = (InTargetPad == ERolloutTargetPad::PadB)
		? PadBApproachM[UE_ARRAY_COUNT(PadBApproachM) - 1]
		: PadAApproachM[UE_ARRAY_COUNT(PadAApproachM) - 1];
	return GetActorTransform().TransformPosition(ToCm(EndM));
}

float ARolloutTransportActor::GetCorridorLengthM(ERolloutVehicleKind Vehicle, ERolloutTargetPad InTargetPad) const
{
	TArray<FVector> Pts;
	BuildRouteWaypoints(Vehicle, InTargetPad, Pts);
	double TotalCm = 0.0;
	for (int32 i = 1; i < Pts.Num(); ++i)
	{
		TotalCm += FVector::Dist2D(Pts[i - 1], Pts[i]);
	}
	return static_cast<float>(TotalCm * 0.01);
}

float ARolloutTransportActor::GetRealRolloutDurationS(ERolloutVehicleKind Vehicle) const
{
	const float Speed = FMath::Max(0.1f, RealRolloutSpeedMps);
	return GetCorridorLengthM(Vehicle, TargetPad) / Speed;
}
