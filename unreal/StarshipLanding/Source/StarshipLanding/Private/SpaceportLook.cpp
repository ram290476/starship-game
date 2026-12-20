#include "SpaceportLook.h"
#include "SiteData.h"
#include "StarshipLanding.h"
#include "VehicleMeshBuilder.h"
#include "FlightCore/FlightCore.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/PointLightComponent.h"
#include "Components/SpotLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Dom/JsonObject.h"
#include "Engine/DirectionalLight.h"
#include "Engine/ExponentialHeightFog.h"
#include "Engine/PostProcessVolume.h"
#include "Engine/StaticMesh.h"
#include "EngineUtils.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "ProceduralMeshComponent.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

namespace SpaceportLookPrivate
{
	// Materials made by tools/unreal/build_look_materials.py (run by the render setup); BasicShapeMaterial otherwise.
	const TCHAR* LookMaterialDir = TEXT("/Game/Materials/Look/");

	float Num(const TSharedPtr<FJsonObject>& O, const TCHAR* Field, float Default)
	{
		double V = Default;
		if (O.IsValid()) { O->TryGetNumberField(Field, V); }
		return static_cast<float>(V);
	}

	bool Flag(const TSharedPtr<FJsonObject>& O, const TCHAR* Field, bool Default)
	{
		bool V = Default;
		if (O.IsValid()) { O->TryGetBoolField(Field, V); }
		return V;
	}

	FLinearColor Color(const TSharedPtr<FJsonObject>& O, const TCHAR* Field, const FLinearColor& Default)
	{
		const TArray<TSharedPtr<FJsonValue>>* Arr = nullptr;
		if (!O.IsValid() || !O->TryGetArrayField(Field, Arr) || !Arr || Arr->Num() < 3) { return Default; }
		return FLinearColor(static_cast<float>((*Arr)[0]->AsNumber()), static_cast<float>((*Arr)[1]->AsNumber()),
			static_cast<float>((*Arr)[2]->AsNumber()));
	}

	TSharedPtr<FJsonObject> Obj(const TSharedPtr<FJsonObject>& O, const TCHAR* Field)
	{
		const TSharedPtr<FJsonObject>* Out = nullptr;
		return (O.IsValid() && O->TryGetObjectField(Field, Out) && Out) ? *Out : nullptr;
	}

}

FSpaceportLook FSpaceportLook::Load(const FString& Name)
{
	using namespace SpaceportLookPrivate;
	FSpaceportLook L;
	FString Text;
	const FString Path = FPaths::ProjectContentDir() / TEXT("Data/SiteLook.json");
	if (!FFileHelper::LoadFileToString(Text, *Path))
	{
		UE_LOG(LogStarship, Warning, TEXT("Missing %s; site look off"), *Path);
		return L;
	}
	TSharedPtr<FJsonObject> Root;
	const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(Text);
	if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid()) { return L; }
	const FString Wanted = Name.IsEmpty() ? Root->GetStringField(TEXT("default")) : Name;
	const TSharedPtr<FJsonObject> J = Obj(Obj(Root, TEXT("looks")), *Wanted);
	if (!J.IsValid())
	{
		UE_LOG(LogStarship, Warning, TEXT("No look '%s' in SiteLook.json"), *Wanted);
		return L;
	}
	L.bValid = true;
	const TSharedPtr<FJsonObject> Sun = Obj(J, TEXT("sun")), Sky = Obj(J, TEXT("sky")), Post = Obj(J, TEXT("post"));
	const TSharedPtr<FJsonObject> Ground = Obj(J, TEXT("ground")), Stacks = Obj(J, TEXT("stacks"));
	const TSharedPtr<FJsonObject> Tl = Obj(J, TEXT("towerLights")), Av = Obj(J, TEXT("avenue"));
	const TSharedPtr<FJsonObject> Sv = Obj(J, TEXT("serviceVehicles")), Tr = Obj(J, TEXT("transporter"));
	L.SunElevationDeg = Num(Sun, TEXT("elevationDeg"), L.SunElevationDeg);
	L.SunAzimuthDeg = Num(Sun, TEXT("azimuthDeg"), L.SunAzimuthDeg);
	L.SunColor = Color(Sun, TEXT("color"), L.SunColor);
	L.SunIntensity = Num(Sun, TEXT("intensity"), L.SunIntensity);
	L.FogDensity = Num(Sky, TEXT("fogDensity"), L.FogDensity);
	L.FogInscattering = Color(Sky, TEXT("fogInscattering"), L.FogInscattering);
	L.ExposureBias = Num(Post, TEXT("exposureBias"), L.ExposureBias);
	L.Bloom = Num(Post, TEXT("bloom"), L.Bloom);
	L.WhiteTempK = Num(Post, TEXT("whiteTempK"), L.WhiteTempK);
	L.Saturation = Num(Post, TEXT("saturation"), L.Saturation);
	L.GroundColor = Color(Ground, TEXT("color"), L.GroundColor);
	L.GroundRoughness = Num(Ground, TEXT("roughness"), L.GroundRoughness);
	L.ApronRadiusM = Num(Ground, TEXT("apronRadiusM"), L.ApronRadiusM);
	L.bStacksOnEveryPad = Flag(Stacks, TEXT("onEveryPad"), L.bStacksOnEveryPad);
	L.bSkipFlownPad = Flag(Stacks, TEXT("skipFlownPad"), L.bSkipFlownPad);
	L.bVapour = Flag(Stacks, TEXT("vapour"), L.bVapour);
	L.WorkColor = Color(Tl, TEXT("workColor"), L.WorkColor);
	L.WorkSpacingM = FMath::Max(5.f, Num(Tl, TEXT("workSpacingM"), L.WorkSpacingM));
	L.WorkIntensityCd = Num(Tl, TEXT("workIntensityCd"), L.WorkIntensityCd);
	L.WorkRadiusM = Num(Tl, TEXT("workRadiusM"), L.WorkRadiusM);
	L.BeaconColor = Color(Tl, TEXT("beaconColor"), L.BeaconColor);
	L.BeaconBlinkHz = Num(Tl, TEXT("beaconBlinkHz"), L.BeaconBlinkHz);
	L.BeaconIntensityCd = Num(Tl, TEXT("beaconIntensityCd"), L.BeaconIntensityCd);
	L.FloodIntensityCd = Num(Tl, TEXT("floodIntensityCd"), L.FloodIntensityCd);
	L.FloodRadiusM = Num(Tl, TEXT("floodRadiusM"), L.FloodRadiusM);
	L.AvenueOffsetM = Num(Av, TEXT("offsetM"), L.AvenueOffsetM);
	L.AvenueWidthM = Num(Av, TEXT("widthM"), L.AvenueWidthM);
	L.AvenueOverhangM = Num(Av, TEXT("overhangM"), L.AvenueOverhangM);
	L.EdgeLightColor = Color(Av, TEXT("edgeLightColor"), L.EdgeLightColor);
	L.EdgeLightSpacingM = FMath::Max(2.f, Num(Av, TEXT("edgeLightSpacingM"), L.EdgeLightSpacingM));
	L.CentreLineColor = Color(Av, TEXT("centreLineColor"), L.CentreLineColor);
	L.CentreDashM = FMath::Max(0.5f, Num(Av, TEXT("centreDashM"), L.CentreDashM));
	L.CentreGapM = FMath::Max(0.5f, Num(Av, TEXT("centreGapM"), L.CentreGapM));
	L.VehiclesPerPad = FMath::Max(0, static_cast<int32>(Num(Sv, TEXT("perPad"), static_cast<float>(L.VehiclesPerPad))));
	L.HeadlightColor = Color(Sv, TEXT("headlightColor"), L.HeadlightColor);
	L.bTransporter = Flag(Tr, TEXT("enabled"), L.bTransporter);
	L.TransporterSpeedMs = Num(Tr, TEXT("speedMs"), L.TransporterSpeedMs);
	L.TransporterLightColor = Color(Tr, TEXT("lightColor"), L.TransporterLightColor);
	return L;
}

ASpaceportLookActor::ASpaceportLookActor()
{
	PrimaryActorTick.bCanEverTick = true;
	Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	SetRootComponent(Root);
}

UMaterialInterface* ASpaceportLookActor::LookMaterial(const TCHAR* Name) const
{
	const FString Path = FString(SpaceportLookPrivate::LookMaterialDir) + Name + TEXT(".") + Name;
	UMaterialInterface* M = LoadObject<UMaterialInterface>(nullptr, *Path);
	return M ? M : LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
}

UMaterialInstanceDynamic* ASpaceportLookActor::Emissive(const FLinearColor& InColor, float Intensity)
{
	UMaterialInstanceDynamic* Mid = UMaterialInstanceDynamic::Create(LookMaterial(TEXT("M_LookEmissive")), this);
	if (!Mid) { return nullptr; }
	// M_LookEmissive reads Color and Intensity; BasicShapeMaterial (the fallback) reads Color only.
	Mid->SetVectorParameterValue(TEXT("Color"), InColor);
	Mid->SetScalarParameterValue(TEXT("Intensity"), Intensity);
	Mids.Add(Mid);
	return Mid;
}

UInstancedStaticMeshComponent* ASpaceportLookActor::MakeInstanced(UStaticMesh* Mesh, UMaterialInterface* Material)
{
	UInstancedStaticMeshComponent* Ism = NewObject<UInstancedStaticMeshComponent>(this);
	Ism->SetupAttachment(Root);
	Ism->SetStaticMesh(Mesh);
	if (Material) { Ism->SetMaterial(0, Material); }
	Ism->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Ism->SetCastShadow(false);
	Ism->RegisterComponent();
	return Ism;
}

UPointLightComponent* ASpaceportLookActor::AddPointLight(const FVector& LocCm, const FLinearColor& InColor, float IntensityCd, float RadiusM)
{
	UPointLightComponent* L = NewObject<UPointLightComponent>(this);
	L->SetupAttachment(Root);
	L->SetMobility(EComponentMobility::Movable);
	L->SetRelativeLocation(LocCm);
	L->SetIntensityUnits(ELightUnits::Candelas);
	L->SetIntensity(IntensityCd);
	L->SetLightColor(InColor);
	L->SetAttenuationRadius(RadiusM * 100.f);
	L->SetCastShadows(false);
	L->RegisterComponent();
	return L;
}

void ASpaceportLookActor::AddStack(USceneComponent* Parent, const FVector& BaseCm, bool bVapourHere)
{
	// A full stack: Super Heavy with the ship on top, the same procedural meshes the pawn falls back to.
	const FlightCore::FVehicleConstants& Booster = FlightCore::GetVehicle(FlightCore::EVehicle::Booster);
	const FlightCore::FVehicleConstants& Ship = FlightCore::GetVehicle(FlightCore::EVehicle::Ship);
	UProceduralMeshComponent* B = NewObject<UProceduralMeshComponent>(this);
	B->SetupAttachment(Parent);
	B->SetRelativeLocation(BaseCm);
	B->RegisterComponent();
	VehicleMeshBuilder::BuildSuperHeavy(B, Booster.Height, Booster.Diameter);
	UProceduralMeshComponent* S = NewObject<UProceduralMeshComponent>(this);
	S->SetupAttachment(Parent);
	S->SetRelativeLocation(BaseCm + FVector(0.0, 0.0, Booster.Height * 100.0));
	S->RegisterComponent();
	VehicleMeshBuilder::BuildStarship(S, Ship.Height, Ship.Diameter);
	StackMeshes.Add(B);
	StackMeshes.Add(S);

	if (!bVapourHere) { return; }
	// Cryogenic venting at the booster's top and the ship's quick disconnect, as in the reference.
	UStaticMesh* Sphere = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Sphere.Sphere"));
	UMaterialInterface* Vapour = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Materials/Look/M_LookVapor.M_LookVapor"));
	if (!Sphere || !Vapour) { return; }
	for (const double ZM : { Booster.Height - 2.0, Booster.Height + 8.0 })
	{
		UStaticMeshComponent* Puff = NewObject<UStaticMeshComponent>(this);
		Puff->SetupAttachment(Parent);
		Puff->SetStaticMesh(Sphere);
		Puff->SetMaterial(0, Vapour);
		Puff->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Puff->SetCastShadow(false);
		Puff->SetRelativeLocation(BaseCm + FVector(650.0, 0.0, ZM * 100.0));
		Puff->SetRelativeScale3D(FVector(0.12, 0.08, 0.08));
		Puff->RegisterComponent();
		VapourPuffs.Add(Puff);
	}
}

void ASpaceportLookActor::Build(const FSiteInfo& Site, const FString& FlownPadId, const FSpaceportLook& InLook)
{
	Look = InLook;
	if (!Look.bValid || Site.Pads.Num() == 0) { return; }
	UStaticMesh* Cube = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
	UStaticMesh* Cylinder = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
	if (!Cube || !Cylinder) { return; }

	// --- Layout, the same rule as tools/verify/site_look.py build_layout().
	TArray<FVector2D> Pts;
	for (const FPadInfo& P : Site.Pads) { Pts.Add(P.LocalM); }
	FVector2D Mean(0, 0);
	for (const FVector2D& P : Pts) { Mean += P; }
	Mean /= static_cast<double>(Pts.Num());
	FVector2D Axis(1, 0);
	if (Pts.Num() >= 2)
	{
		double Cxx = 0, Cyy = 0, Cxy = 0;
		for (const FVector2D& P : Pts)
		{
			Cxx += (P.X - Mean.X) * (P.X - Mean.X);
			Cyy += (P.Y - Mean.Y) * (P.Y - Mean.Y);
			Cxy += (P.X - Mean.X) * (P.Y - Mean.Y);
		}
		const double A = 0.5 * FMath::Atan2(2.0 * Cxy, Cxx - Cyy);
		Axis = FVector2D(FMath::Cos(A), FMath::Sin(A));
	}
	FVector2D Normal(-Axis.Y, Axis.X);
	FVector2D TowerOff(0, 0);
	int32 Towers = 0;
	for (const FPadInfo& P : Site.Pads)
	{
		if (P.bHasTower) { TowerOff += P.TowerLocalM - P.LocalM; ++Towers; }
	}
	// The avenue runs on the side away from the towers.
	if (Towers > 0 && FVector2D::DotProduct(TowerOff / Towers, Normal) > 0) { Normal = -Normal; }
	double MinAlong = TNumericLimits<double>::Max(), MaxAlong = TNumericLimits<double>::Lowest();
	double MaxAcross = TNumericLimits<double>::Lowest();
	for (const FVector2D& P : Pts)
	{
		MinAlong = FMath::Min(MinAlong, FVector2D::DotProduct(P - Mean, Axis));
		MaxAlong = FMath::Max(MaxAlong, FVector2D::DotProduct(P - Mean, Axis));
		MaxAcross = FMath::Max(MaxAcross, FVector2D::DotProduct(P - Mean, Normal));
	}
	const double Off = MaxAcross + Look.AvenueOffsetM;
	const double S0 = MinAlong - Look.AvenueOverhangM, S1 = MaxAlong + Look.AvenueOverhangM;
	const FVector2D A2 = Mean + Axis * S0 + Normal * Off;
	const FVector Dir(Axis.X, Axis.Y, 0.0);
	const FVector Nrm(Normal.X, Normal.Y, 0.0);
	AvenueStartCm = FVector(A2.X, A2.Y, 0.0) * 100.0;
	AvenueDir = Dir;
	AvenueLengthCm = (S1 - S0) * 100.0;
	const FRotator AvenueRot = Dir.Rotation();

	// --- Wet ground: an apron under each pad and the avenue itself.
	UMaterialInstanceDynamic* Wet = UMaterialInstanceDynamic::Create(LookMaterial(TEXT("M_LookWetGround")), this);
	if (Wet)
	{
		Wet->SetVectorParameterValue(TEXT("Color"), Look.GroundColor);
		Wet->SetScalarParameterValue(TEXT("Roughness"), Look.GroundRoughness);
		Mids.Add(Wet);
	}
	UInstancedStaticMeshComponent* Aprons = MakeInstanced(Cylinder, Wet);
	for (const FPadInfo& P : Site.Pads)
	{
		// The engine cylinder is 100 cm wide and 100 cm tall.
		Aprons->AddInstance(FTransform(FRotator::ZeroRotator, FVector(P.LocalM.X, P.LocalM.Y, 0.0) * 100.0 + FVector(0, 0, -45.0),
			FVector(Look.ApronRadiusM * 2.0, Look.ApronRadiusM * 2.0, 0.1)));
	}
	UInstancedStaticMeshComponent* Road = MakeInstanced(Cube, Wet);
	Road->AddInstance(FTransform(AvenueRot, AvenueStartCm + Dir * (AvenueLengthCm * 0.5) + FVector(0, 0, -40.0),
		FVector(AvenueLengthCm / 100.0, Look.AvenueWidthM, 0.1)));

	// --- Avenue lights: blue edge studs and a dashed amber centre line (emissive, one draw call each).
	UInstancedStaticMeshComponent* Edge = MakeInstanced(Cube, Emissive(Look.EdgeLightColor, 60.f));
	const double Half = Look.AvenueWidthM * 50.0;
	for (double T = 0.0; T <= AvenueLengthCm + 1.0; T += Look.EdgeLightSpacingM * 100.0)
	{
		for (const double Side : { -1.0, 1.0 })
		{
			Edge->AddInstance(FTransform(AvenueRot, AvenueStartCm + Dir * T + Nrm * (Half * Side) + FVector(0, 0, 15.0), FVector(0.4, 0.4, 0.3)));
		}
	}
	UInstancedStaticMeshComponent* Centre = MakeInstanced(Cube, Emissive(Look.CentreLineColor, 8.f));
	for (double T = 0.0; T + Look.CentreDashM * 100.0 <= AvenueLengthCm; T += (Look.CentreDashM + Look.CentreGapM) * 100.0)
	{
		Centre->AddInstance(FTransform(AvenueRot, AvenueStartCm + Dir * (T + Look.CentreDashM * 50.0) + FVector(0, 0, -28.0),
			FVector(Look.CentreDashM, 0.3, 0.05)));
	}

	// --- Stacks, tower lights, service vehicles.
	UInstancedStaticMeshComponent* Work = MakeInstanced(Cube, Emissive(Look.WorkColor, 40.f));
	BeaconMid = Emissive(Look.BeaconColor, 80.f);
	UInstancedStaticMeshComponent* Beacons = MakeInstanced(Cube, BeaconMid);
	UInstancedStaticMeshComponent* Trucks = MakeInstanced(Cube, LookMaterial(TEXT("M_LookWetGround")));
	UInstancedStaticMeshComponent* Headlights = MakeInstanced(Cube, Emissive(Look.HeadlightColor, 30.f));
	for (const FPadInfo& P : Site.Pads)
	{
		const FVector PadCm(P.LocalM.X * 100.0, P.LocalM.Y * 100.0, 0.0);
		const bool bStack = Look.bStacksOnEveryPad && !(Look.bSkipFlownPad && P.Id == FlownPadId);
		if (bStack) { AddStack(Root, PadCm, Look.bVapour); }
		if (P.bHasTower)
		{
			const FVector TowerCm(P.TowerLocalM.X * 100.0, P.TowerLocalM.Y * 100.0, 0.0);
			for (double H = 20.0; H <= P.TowerHeightM - 10.0; H += Look.WorkSpacingM)
			{
				Work->AddInstance(FTransform(FRotator::ZeroRotator, TowerCm + FVector(0, 0, H * 100.0), FVector(0.6, 0.6, 0.4)));
			}
			// One amber light halfway up washes the stack; a red beacon blinks on top; a flood lights the pad.
			AddPointLight(TowerCm + FVector(0, 0, P.TowerHeightM * 50.0), Look.WorkColor, Look.WorkIntensityCd, Look.WorkRadiusM);
			const FVector BeaconCm = TowerCm + FVector(0, 0, (P.TowerHeightM + 2.0) * 100.0);
			Beacons->AddInstance(FTransform(FRotator::ZeroRotator, BeaconCm, FVector(1.0, 1.0, 1.0)));
			BeaconLights.Add(AddPointLight(BeaconCm, Look.BeaconColor, Look.BeaconIntensityCd, 60.f));
			USpotLightComponent* Flood = NewObject<USpotLightComponent>(this);
			Flood->SetupAttachment(Root);
			Flood->SetMobility(EComponentMobility::Movable);
			const FVector FloodCm = TowerCm + FVector(0, 0, 40.0 * 100.0);
			Flood->SetRelativeLocation(FloodCm);
			Flood->SetRelativeRotation((PadCm + FVector(0, 0, 3000.0) - FloodCm).Rotation());
			Flood->SetIntensityUnits(ELightUnits::Candelas);
			Flood->SetIntensity(Look.FloodIntensityCd);
			Flood->SetLightColor(Look.WorkColor);
			Flood->SetAttenuationRadius(Look.FloodRadiusM * 100.f);
			Flood->SetOuterConeAngle(40.f);
			Flood->SetInnerConeAngle(20.f);
			Flood->SetCastShadows(false);
			Flood->RegisterComponent();
		}
		for (int32 K = 0; K < Look.VehiclesPerPad; ++K)
		{
			const double AlongOff = (K - (Look.VehiclesPerPad - 1) * 0.5) * 1800.0;
			const FVector TruckCm = PadCm + Nrm * 4500.0 + Dir * AlongOff + FVector(0, 0, 100.0);
			Trucks->AddInstance(FTransform(AvenueRot, TruckCm, FVector(5.5, 2.2, 2.0)));
			for (const double Side : { -1.0, 1.0 })
			{
				Headlights->AddInstance(FTransform(AvenueRot, TruckCm + Dir * 280.0 + Nrm * (70.0 * Side), FVector(0.1, 0.3, 0.15)));
			}
		}
	}

	// --- Gigabays on the tile: a red beacon on the roof and amber work lights along the door edges.
	for (const FGigabayInfo& Bay : Site.Gigabays)
	{
		if (!Bay.bOnTile) { continue; }
		const FVector BayCm(Bay.LocalM.X * 100.0, Bay.LocalM.Y * 100.0, 0.0);
		const FVector RoofCm = BayCm + FVector(0, 0, (Bay.HeightM + 2.0) * 100.0);
		Beacons->AddInstance(FTransform(FRotator::ZeroRotator, RoofCm, FVector(1.0, 1.0, 1.0)));
		BeaconLights.Add(AddPointLight(RoofCm, Look.BeaconColor, Look.BeaconIntensityCd, 60.f));
		for (double H = 10.0; H <= Bay.HeightM - 5.0; H += Look.WorkSpacingM * 0.5)
		{
			for (const double Side : { -1.0, 1.0 })
			{
				Work->AddInstance(FTransform(FRotator::ZeroRotator, BayCm + FVector(Side * 4000.0, 0.0, H * 100.0), FVector(0.6, 0.6, 0.4)));
			}
		}
		AddPointLight(BayCm + FVector(0, 0, 3000.0), Look.WorkColor, Look.WorkIntensityCd, Look.WorkRadiusM * 1.5f);
	}

	// --- A full stack riding a lit transporter along the avenue (moved in Tick).
	if (Look.bTransporter && AvenueLengthCm > 0.0)
	{
		Transporter = NewObject<USceneComponent>(this);
		Transporter->SetupAttachment(Root);
		Transporter->SetRelativeLocation(AvenueStartCm + AvenueDir * (0.5 * AvenueLengthCm));
		Transporter->RegisterComponent();
		UStaticMeshComponent* Deck = NewObject<UStaticMeshComponent>(this);
		Deck->SetupAttachment(Transporter);
		Deck->SetStaticMesh(Cube);
		Deck->SetMaterial(0, LookMaterial(TEXT("M_LookWetGround")));
		Deck->SetRelativeLocation(FVector(0, 0, 150.0));
		Deck->SetRelativeScale3D(FVector(24.0, 18.0, 3.0));
		Deck->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Deck->RegisterComponent();
		UStaticMeshComponent* Strip = NewObject<UStaticMeshComponent>(this);
		Strip->SetupAttachment(Transporter);
		Strip->SetStaticMesh(Cylinder);
		Strip->SetMaterial(0, Emissive(Look.TransporterLightColor, 30.f));
		Strip->SetRelativeLocation(FVector(0, 0, 320.0));
		Strip->SetRelativeScale3D(FVector(11.0, 11.0, 0.15));
		Strip->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Strip->RegisterComponent();
		AddStack(Transporter, FVector(0, 0, 330.0), false);
		UPointLightComponent* Glow = NewObject<UPointLightComponent>(this);
		Glow->SetupAttachment(Transporter);
		Glow->SetMobility(EComponentMobility::Movable);
		Glow->SetRelativeLocation(FVector(0, 0, 400.0));
		Glow->SetIntensityUnits(ELightUnits::Candelas);
		Glow->SetIntensity(3000.f);
		Glow->SetLightColor(Look.TransporterLightColor);
		Glow->SetAttenuationRadius(4000.f);
		Glow->SetCastShadows(false);
		Glow->RegisterComponent();
	}
	UE_LOG(LogStarship, Log, TEXT("Site look: %s dressed with %d stacks (transporter included), avenue %.0f m"), *Site.Id,
		StackMeshes.Num() / 2, AvenueLengthCm / 100.0);
}

void ASpaceportLookActor::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	TransporterTimeS += DeltaSeconds;
	// Beacons: on for the first 30% of each cycle, like an aviation obstruction light.
	const double Phase = FMath::Fmod(TransporterTimeS * FMath::Max(0.01f, Look.BeaconBlinkHz), 1.0);
	const bool bOn = Phase < 0.3;
	for (UPointLightComponent* L : BeaconLights) { if (L) { L->SetIntensity(bOn ? Look.BeaconIntensityCd : 0.f); } }
	if (BeaconMid) { BeaconMid->SetScalarParameterValue(TEXT("Intensity"), bOn ? 80.f : 2.f); }
	// Vapour breathes slowly.
	for (int32 I = 0; I < VapourPuffs.Num(); ++I)
	{
		const double S = 0.08 + 0.03 * FMath::Sin(TransporterTimeS * 0.9 + I * 1.7);
		VapourPuffs[I]->SetRelativeScale3D(FVector(S * 1.6, S, S));
	}
	// The transporter drives back and forth along the avenue from its middle (same rule as
	// site_look.transporter_position).
	if (Transporter && AvenueLengthCm > 0.0)
	{
		double D = FMath::Fmod(0.5 * AvenueLengthCm + TransporterTimeS * Look.TransporterSpeedMs * 100.0, 2.0 * AvenueLengthCm);
		if (D > AvenueLengthCm) { D = 2.0 * AvenueLengthCm - D; }
		Transporter->SetRelativeLocation(AvenueStartCm + AvenueDir * D);
	}
}

void ASpaceportLookActor::ApplyLighting(UWorld* World, const FSpaceportLook& Look)
{
	if (!World || !Look.bValid) { return; }
	for (TActorIterator<ADirectionalLight> It(World); It; ++It)
	{
		if (ULightComponent* Sun = It->GetLightComponent())
		{
			Sun->SetMobility(EComponentMobility::Movable);
			Sun->SetIntensity(Look.SunIntensity);
			Sun->SetLightColor(Look.SunColor);
		}
		It->GetRootComponent()->SetMobility(EComponentMobility::Movable);
		It->SetActorRotation(FRotator(-Look.SunElevationDeg, Look.SunAzimuthDeg, 0.f));
	}
	for (TActorIterator<AExponentialHeightFog> It(World); It; ++It)
	{
		if (UExponentialHeightFogComponent* Fog = It->GetComponent())
		{
			Fog->SetFogDensity(Look.FogDensity);
			Fog->SetFogInscatteringColor(Look.FogInscattering);
		}
	}
	for (TActorIterator<APostProcessVolume> It(World); It; ++It)
	{
		if (!It->bUnbound) { continue; }
		FPostProcessSettings& S = It->Settings;
		S.bOverride_AutoExposureBias = true;
		S.AutoExposureBias = Look.ExposureBias;
		S.bOverride_BloomIntensity = true;
		S.BloomIntensity = Look.Bloom;
		S.bOverride_WhiteTemp = true;
		S.WhiteTemp = Look.WhiteTempK;
		S.bOverride_ColorSaturation = true;
		S.ColorSaturation = FVector4(Look.Saturation, Look.Saturation, Look.Saturation, 1.f);
	}
}
