#include "LaunchSiteProps.h"
#include "FlightCore/FlightCore.h"
#include "Components/StaticMeshComponent.h"
#include "Materials/MaterialInterface.h"
#include "UObject/ConstructorHelpers.h"

namespace LaunchSitePropsPrivate
{
	constexpr double PadDiameterM = 56.0;
	constexpr double BlastDiameterM = 20.0;
	constexpr double TowerHalfSpanM = 5.5;  // 11 m square lattice truss
	constexpr double ColumnWidthM = 1.35;
	constexpr double ArmLengthM = 32.0;
	constexpr double ArmGapM = 10.2;

	UMaterialInterface* TryMat(const TCHAR* Path)
	{
		return LoadObject<UMaterialInterface>(nullptr, Path);
	}
}

ALaunchPadProp::ALaunchPadProp()
{
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Cylinder(TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
	Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	SetRootComponent(Root);

	Slab = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Slab"));
	Slab->SetupAttachment(Root);
	if (Cylinder.Succeeded()) { Slab->SetStaticMesh(Cylinder.Object); }
	Slab->SetRelativeScale3D(FVector(LaunchSitePropsPrivate::PadDiameterM, LaunchSitePropsPrivate::PadDiameterM, 1.2));

	BlastCircle = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("BlastCircle"));
	BlastCircle->SetupAttachment(Root);
	if (Cylinder.Succeeded()) { BlastCircle->SetStaticMesh(Cylinder.Object); }
	BlastCircle->SetRelativeScale3D(FVector(LaunchSitePropsPrivate::BlastDiameterM, LaunchSitePropsPrivate::BlastDiameterM, 1.25));
	BlastCircle->SetRelativeLocation(FVector(0.0, 0.0, 4.0));
}

void ALaunchPadProp::Configure(bool bWithOlmRing)
{
	using namespace LaunchSitePropsPrivate;
	if (UMaterialInterface* Concrete = TryMat(TEXT("/Game/Materials/M_ConcretePad.M_ConcretePad"))) { Slab->SetMaterial(0, Concrete); }
	UMaterialInterface* Dark = TryMat(TEXT("/Game/Materials/M_DarkMetal.M_DarkMetal"));
	if (Dark) { BlastCircle->SetMaterial(0, Dark); }

	if (!bWithOlmRing) { return; }
	// 6-legged Orbital Launch Mount ring around the pad center (height ~18 m, radius ~9 m).
	UStaticMesh* Cyl = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
	UMaterialInterface* Steel = TryMat(TEXT("/Game/Materials/M_TowerSteel.M_TowerSteel"));
	if (!Cyl) { return; }
	for (int32 I = 0; I < 6; ++I)
	{
		const double A = 2.0 * UE_DOUBLE_PI * I / 6.0;
		UStaticMeshComponent* Leg = NewObject<UStaticMeshComponent>(this);
		Leg->SetupAttachment(Root);
		Leg->SetStaticMesh(Cyl);
		if (Steel) { Leg->SetMaterial(0, Steel); }
		Leg->SetRelativeScale3D(FVector(2.2, 2.2, 18.0));
		Leg->SetRelativeLocation(FVector(950.0 * FMath::Cos(A), 950.0 * FMath::Sin(A), 900.0));
		Leg->RegisterComponent();
		OlmParts.Add(Leg);
	}
}

ALaunchTowerProp::ALaunchTowerProp()
{
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Cube(TEXT("/Engine/BasicShapes/Cube.Cube"));
	Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	SetRootComponent(Root);

	Carriage = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Carriage"));
	ArmLeft = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("ArmLeft"));
	ArmRight = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("ArmRight"));
	for (UStaticMeshComponent* C : { Carriage.Get(), ArmLeft.Get(), ArmRight.Get() })
	{
		C->SetupAttachment(Root);
		if (Cube.Succeeded()) { C->SetStaticMesh(Cube.Object); }
	}
}

void ALaunchTowerProp::Configure(float HeightM, const FVector& PadWorldCm)
{
	using namespace LaunchSitePropsPrivate;
	UStaticMesh* Cube = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
	UMaterialInterface* Steel = TryMat(TEXT("/Game/Materials/M_TowerSteel.M_TowerSteel"));
	UMaterialInterface* Dark = TryMat(TEXT("/Game/Materials/M_DarkMetal.M_DarkMetal"));

	FVector ToPad = PadWorldCm - GetActorLocation();
	ToPad.Z = 0.0;
	if (!ToPad.IsNearlyZero()) { SetActorRotation(ToPad.Rotation()); }

	auto AddBeam = [&](const FVector& LocCm, const FVector& ScaleM, UMaterialInterface* Mat)
	{
		if (!Cube) { return; }
		UStaticMeshComponent* B = NewObject<UStaticMeshComponent>(this);
		B->SetupAttachment(Root);
		B->SetStaticMesh(Cube);
		if (Mat) { B->SetMaterial(0, Mat); }
		B->SetRelativeLocation(LocCm);
		B->SetRelativeScale3D(ScaleM);
		B->RegisterComponent();
		StructuralParts.Add(B);
	};

	// 4 vertical corner columns of the open-lattice Mechazilla tower.
	const double SpanCm = TowerHalfSpanM * 100.0;
	for (double SX : { -1.0, 1.0 })
	{
		for (double SY : { -1.0, 1.0 })
		{
			AddBeam(FVector(SX * SpanCm, SY * SpanCm, HeightM * 50.0), FVector(ColumnWidthM, ColumnWidthM, HeightM), Steel);
		}
	}
	// Horizontal cross-bracing decks every 12 m up the tower.
	const double FullSpanM = TowerHalfSpanM * 2.0 + ColumnWidthM;
	for (double ZM = 12.0; ZM <= HeightM; ZM += 12.0)
	{
		const double ZCm = ZM * 100.0;
		AddBeam(FVector(0.0, +SpanCm, ZCm), FVector(FullSpanM, 0.8, 0.9), Steel);
		AddBeam(FVector(0.0, -SpanCm, ZCm), FVector(FullSpanM, 0.8, 0.9), Steel);
		AddBeam(FVector(+SpanCm, 0.0, ZCm), FVector(0.8, FullSpanM, 0.9), Steel);
		AddBeam(FVector(-SpanCm, 0.0, ZCm), FVector(0.8, FullSpanM, 0.9), Steel);
	}
	// Top crown frame + lightning mast.
	AddBeam(FVector(0.0, 0.0, HeightM * 100.0), FVector(FullSpanM, FullSpanM, 1.5), Dark);
	AddBeam(FVector(0.0, 0.0, (HeightM + 8.0) * 100.0), FVector(0.45, 0.45, 16.0), Dark);

	// Chopstick carriage and dual tapered catch arms at ChopstickAltitudeM.
	const double ArmZ = FlightCore::ChopstickAltitudeM * 100.0;
	const double ArmX = (TowerHalfSpanM + ArmLengthM * 0.5) * 100.0;
	if (Dark) { Carriage->SetMaterial(0, Dark); }
	if (Steel) { ArmLeft->SetMaterial(0, Steel); ArmRight->SetMaterial(0, Steel); }
	Carriage->SetRelativeLocation(FVector(SpanCm + 120.0, 0.0, ArmZ));
	Carriage->SetRelativeScale3D(FVector(3.2, FullSpanM + 2.0, 7.5));
	ArmLeft->SetRelativeScale3D(FVector(ArmLengthM, 1.6, 2.4));
	ArmRight->SetRelativeScale3D(FVector(ArmLengthM, 1.6, 2.4));
	ArmLeft->SetRelativeLocation(FVector(ArmX, -ArmGapM * 50.0, ArmZ));
	ArmRight->SetRelativeLocation(FVector(ArmX, +ArmGapM * 50.0, ArmZ));
}

ATankFarmProp::ATankFarmProp()
{
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Cylinder(TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
	Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	SetRootComponent(Root);

	// Prefer the modular EnvKit Starbase tank farm when imported into /Game/EnvKit/.
	if (UStaticMesh* StarbaseKit = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/EnvKit/SM_TankFarm_Starbase.SM_TankFarm_Starbase")))
	{
		KitMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("StarbaseTankFarmKit"));
		KitMesh->SetupAttachment(Root);
		KitMesh->SetStaticMesh(StarbaseKit);
		return;
	}

	// Fallback: 6 vertical cryo LOX/CH4 storage tanks (2 rows of 3, each 9 m x 24 m).
	for (int32 I = 0; I < 6; ++I)
	{
		UStaticMeshComponent* T = CreateDefaultSubobject<UStaticMeshComponent>(*FString::Printf(TEXT("CryoTank_%d"), I));
		T->SetupAttachment(Root);
		if (Cylinder.Succeeded()) { T->SetStaticMesh(Cylinder.Object); }
		const double X = (I % 3 - 1) * 1600.0;
		const double Y = (I / 3 - 0.5) * 1600.0;
		T->SetRelativeLocation(FVector(X, Y, 1200.0));
		T->SetRelativeScale3D(FVector(9.0, 9.0, 24.0));
		if (UMaterialInterface* White = LaunchSitePropsPrivate::TryMat(TEXT("/Game/Materials/M_CryoTank.M_CryoTank")))
		{
			T->SetMaterial(0, White);
		}
		Tanks.Add(T);
	}
}

AProductionSiteProp::AProductionSiteProp()
{
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Cube(TEXT("/Engine/BasicShapes/Cube.Cube"));
	Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	SetRootComponent(Root);

	// Prefer the modular EnvKit Starbase Production Site (Gigabay, Mega Bays 1 & 2, Starfactory, rollout yard).
	if (UStaticMesh* ProdKit = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/EnvKit/SM_ProductionSite_Starbase.SM_ProductionSite_Starbase")))
	{
		KitMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("StarbaseProductionSiteKit"));
		KitMesh->SetupAttachment(Root);
		KitMesh->SetStaticMesh(ProdKit);
		return;
	}

	// Procedural fallback masses anchored at Gigabay centroid (OSM way/1413320503) if EnvKit is not yet imported.
	UMaterialInterface* Steel = LaunchSitePropsPrivate::TryMat(TEXT("/Game/Materials/M_TowerSteel.M_TowerSteel"));
	struct FFallbackBox { const TCHAR* Name; FVector LocCm; FVector ScaleM; float YawDeg; };
	const FFallbackBox Boxes[] = {
		{ TEXT("Fallback_Gigabay"),     FVector(0.0, 0.0, 5800.0),       FVector(134.0, 114.6, 116.0), 43.9f },
		{ TEXT("Fallback_MegaBay1"),    FVector(-8730.0, -7750.0, 5000.0), FVector(53.5, 38.1, 100.0), 43.95f },
		{ TEXT("Fallback_MegaBay2"),    FVector(-11325.0, -17437.0, 5000.0), FVector(53.7, 38.1, 100.0), 134.06f },
		{ TEXT("Fallback_Starfactory"), FVector(9189.0, -18894.0, 815.0), FVector(281.0, 342.0, 16.3), 44.04f },
	};
	for (const FFallbackBox& B : Boxes)
	{
		UStaticMeshComponent* M = CreateDefaultSubobject<UStaticMeshComponent>(B.Name);
		M->SetupAttachment(Root);
		if (Cube.Succeeded()) { M->SetStaticMesh(Cube.Object); }
		if (Steel) { M->SetMaterial(0, Steel); }
		M->SetRelativeLocation(B.LocCm);
		M->SetRelativeRotation(FRotator(0.0f, B.YawDeg, 0.0f));
		M->SetRelativeScale3D(B.ScaleM);
		FallbackParts.Add(M);
	}
}

FVector AProductionSiteProp::GetBoosterStagingWorldCm() const
{
	return GetActorTransform().TransformPosition(FVector(-9800.0, -3200.0, 0.0));
}

FVector AProductionSiteProp::GetShipStagingWorldCm() const
{
	return GetActorTransform().TransformPosition(FVector(-13800.0, -11200.0, 0.0));
}

FVector AProductionSiteProp::GetHighway4ExitWorldCm() const
{
	return GetActorTransform().TransformPosition(FVector(5199.0, 9351.0, 0.0));
}

FVector AProductionSiteProp::GetAerialCameraStartWorldCm() const
{
	return GetActorTransform().TransformPosition(FVector(-28000.0, 22000.0, 18500.0));
}

void AProductionSiteProp::SetRolloutStage(int32 StageIndex)
{
	RolloutStage = FMath::Clamp(StageIndex, 0, 2);
}

AGigabayProp::AGigabayProp()
{
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Cube(TEXT("/Engine/BasicShapes/Cube.Cube"));
	Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	SetRootComponent(Root);

	// Prefer the modular EnvKit Gigabay (tools/kit/build_kit.py "SM_Gigabay") when imported into /Game/EnvKit/.
	if (UStaticMesh* GigabayKit = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/EnvKit/SM_Gigabay.SM_Gigabay")))
	{
		KitMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("GigabayKit"));
		KitMesh->SetupAttachment(Root);
		KitMesh->SetStaticMesh(GigabayKit);
		return;
	}
	Shell = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Shell"));
	Shell->SetupAttachment(Root);
	if (Cube.Succeeded()) { Shell->SetStaticMesh(Cube.Object); }
	if (UMaterialInterface* Steel = LaunchSitePropsPrivate::TryMat(TEXT("/Game/Materials/M_TowerSteel.M_TowerSteel")))
	{
		Shell->SetMaterial(0, Steel);
	}
	for (int32 I = 0; I < 2; ++I)
	{
		UStaticMeshComponent* D = CreateDefaultSubobject<UStaticMeshComponent>(*FString::Printf(TEXT("EndDoor_%d"), I));
		D->SetupAttachment(Root);
		if (Cube.Succeeded()) { D->SetStaticMesh(Cube.Object); }
		if (UMaterialInterface* Dark = LaunchSitePropsPrivate::TryMat(TEXT("/Game/Materials/M_DarkMetal.M_DarkMetal")))
		{
			D->SetMaterial(0, Dark);
		}
		Doors.Add(D);
	}
}

void AGigabayProp::Configure(float HeightM)
{
	if (KitMesh) { return; }
	// Footprint from the Starbase Gigabay fallback box (134 m x 114.6 m, OSM way/1413320503); height from Sites.json.
	const double H = FMath::Max(40.0, static_cast<double>(HeightM));
	Shell->SetRelativeScale3D(FVector(134.0, 114.6, H));
	Shell->SetRelativeLocation(FVector(0.0, 0.0, H * 50.0));
	// Two tall end doors, sized to pass a stacked vehicle (game assumption: 20 m wide, 90% of the height).
	for (int32 I = 0; I < Doors.Num(); ++I)
	{
		const double Side = I == 0 ? -1.0 : 1.0;
		Doors[I]->SetRelativeScale3D(FVector(0.6, 20.0, H * 0.9));
		Doors[I]->SetRelativeLocation(FVector(Side * 6730.0, 0.0, H * 45.0));
	}
}
