#include "TowerKitActor.h"
#include "FlightCore/FlightCore.h"
#include "StarshipLanding.h"
#include "Components/HierarchicalInstancedStaticMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"

namespace TowerKitPrivate
{
	UStaticMesh* LoadKitMesh(const TCHAR* Name)
	{
		const FString Path = FString::Printf(TEXT("/Game/EnvKit/%s.%s"), Name, Name);
		return LoadObject<UStaticMesh>(nullptr, *Path);
	}

	bool IsPadB(const FString& Variant)
	{
		return Variant.Contains(TEXT("t2")) || Variant.Contains(TEXT("olm2"));
	}
}

ATowerKitActor::ATowerKitActor()
{
	PrimaryActorTick.bCanEverTick = true;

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
	const bool bT2 = IsPadB(InVariant);
	return LoadKitMesh(bT2 ? TEXT("SM_OLM_PadB") : TEXT("SM_OLM_PadA")) != nullptr;
}

void ATowerKitActor::Configure(const FString& InTowerVariant, const FString& InMountVariant, float HeightM, const FVector& PadWorldCm, bool bInShipCatch)
{
	using namespace TowerKitPrivate;
	TowerVariant = InTowerVariant;
	MountVariant = InMountVariant;
	TowerHeightM = HeightM > 10.f ? HeightM : 144.5f;
	bShipCatch = bInShipCatch;

	const bool bT2 = IsPadB(TowerVariant);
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
	if (UStaticMesh* LeftMesh = LoadKitMesh(bT2 ? TEXT("SM_Chopstick_T2_L") : TEXT("SM_Chopstick_T1_L")))
	{
		ArmLeft->SetStaticMesh(LeftMesh);
		ArmLeft->SetRelativeLocation(FVector(PivotXCm, -PivotYCm, 0.0));
		ArmLeft->SetRelativeRotation(FRotator(0.f, -ArmOpenAngleDeg, 0.f));
	}
	if (UStaticMesh* RightMesh = LoadKitMesh(bT2 ? TEXT("SM_Chopstick_T2_R") : TEXT("SM_Chopstick_T1_R")))
	{
		ArmRight->SetStaticMesh(RightMesh);
		ArmRight->SetRelativeLocation(FVector(PivotXCm, +PivotYCm, 0.0));
		ArmRight->SetRelativeRotation(FRotator(0.f, +ArmOpenAngleDeg, 0.f));
	}
	if (UStaticMesh* QdMesh = LoadKitMesh(bT2 ? TEXT("SM_ShipQD_T2") : TEXT("SM_ShipQD_T1")))
	{
		ShipQDArm->SetStaticMesh(QdMesh);
		ShipQDArm->SetRelativeLocation(FVector(600.0, 520.0, 9200.0));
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
		if (UStaticMesh* Olm = LoadKitMesh(bT2 ? TEXT("SM_OLM_PadB") : TEXT("SM_OLM_PadA")))
		{
			MountStructure->SetStaticMesh(Olm);
			MountStructure->SetRelativeLocation(FVector(PadDistCm, 0.0, 0.0));
		}
	}

	UE_LOG(LogStarship, Log, TEXT("TowerKitActor configured: tower=%s mount=%s height=%.1fm padDist=%.1fm"),
		*TowerVariant, *MountVariant, TowerHeightM, PadDistCm / 100.0);
}

void ATowerKitActor::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	// Static pose in PR 2; FlightCore-driven animation added in PR 5.
}
