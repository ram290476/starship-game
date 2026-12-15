#include "LaunchSiteProps.h"
#include "FlightCore/FlightCore.h"
#include "Components/StaticMeshComponent.h"
#include "UObject/ConstructorHelpers.h"

namespace LaunchSitePropsPrivate
{
	// game assumptions for placeholder geometry (no public engineering drawings are used).
	constexpr double PadDiameterM = 40.0;
	constexpr double MastWidthM = 9.0;
	constexpr double ArmLengthM = 30.0;
	constexpr double ArmGapM = 10.0;
}

ALaunchPadProp::ALaunchPadProp()
{
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Cylinder(TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
	Slab = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Slab"));
	SetRootComponent(Slab);
	if (Cylinder.Succeeded()) { Slab->SetStaticMesh(Cylinder.Object); }
	const double D = LaunchSitePropsPrivate::PadDiameterM;
	Slab->SetRelativeScale3D(FVector(D, D, 1.0));
}

ALaunchTowerProp::ALaunchTowerProp()
{
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Cube(TEXT("/Engine/BasicShapes/Cube.Cube"));
	Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	SetRootComponent(Root);
	Mast = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Mast"));
	ArmLeft = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("ArmLeft"));
	ArmRight = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("ArmRight"));
	for (UStaticMeshComponent* C : { Mast.Get(), ArmLeft.Get(), ArmRight.Get() })
	{
		C->SetupAttachment(Root);
		if (Cube.Succeeded()) { C->SetStaticMesh(Cube.Object); }
	}
}

void ALaunchTowerProp::Configure(float HeightM, const FVector& PadWorldCm)
{
	using namespace LaunchSitePropsPrivate;
	Mast->SetRelativeScale3D(FVector(MastWidthM, MastWidthM, HeightM));
	Mast->SetRelativeLocation(FVector(0, 0, HeightM * 50.0));
	// Face the pad so the chopsticks reach over it.
	FVector ToPad = PadWorldCm - GetActorLocation();
	ToPad.Z = 0;
	if (!ToPad.IsNearlyZero()) { SetActorRotation(ToPad.Rotation()); }
	const double ArmZ = FlightCore::ChopstickAltitudeM * 100.0;
	const double ArmX = (MastWidthM * 0.5 + ArmLengthM * 0.5) * 100.0;
	ArmLeft->SetRelativeScale3D(FVector(ArmLengthM, 1.5, 2.0));
	ArmRight->SetRelativeScale3D(FVector(ArmLengthM, 1.5, 2.0));
	ArmLeft->SetRelativeLocation(FVector(ArmX, -ArmGapM * 50.0, ArmZ));
	ArmRight->SetRelativeLocation(FVector(ArmX, ArmGapM * 50.0, ArmZ));
}
