#include "SpaceportLook.h"
#include "SiteData.h"
#include "StarshipLanding.h"
#include "StarshipPawn.h"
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
#include "UObject/UnrealType.h"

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

	// Engine settings that moved or appeared across 5.x releases are set by name through reflection, so this
	// file compiles on any 5.x engine and a setting the engine lacks is skipped (and logged once).
	bool SetNumber(const UStruct* Type, void* Container, const TCHAR* Name, double V)
	{
		FProperty* P = Type ? Type->FindPropertyByName(Name) : nullptr;
		if (FFloatProperty* F = CastField<FFloatProperty>(P)) { F->SetPropertyValue_InContainer(Container, static_cast<float>(V)); }
		else if (FDoubleProperty* D = CastField<FDoubleProperty>(P)) { D->SetPropertyValue_InContainer(Container, V); }
		else
		{
			UE_LOG(LogStarship, Verbose, TEXT("Site look: no setting %s on %s"), Name, Type ? *Type->GetName() : TEXT("?"));
			return false;
		}
		// Post-process settings only apply with their bOverride_ flag set.
		if (FBoolProperty* B = CastField<FBoolProperty>(Type->FindPropertyByName(*(FString(TEXT("bOverride_")) + Name))))
		{
			B->SetPropertyValue_InContainer(Container, true);
		}
		return true;
	}

	bool SetBool(const UStruct* Type, void* Container, const TCHAR* Name, bool V)
	{
		FBoolProperty* B = Type ? CastField<FBoolProperty>(Type->FindPropertyByName(Name)) : nullptr;
		if (!B) { return false; }
		B->SetPropertyValue_InContainer(Container, V);
		return true;
	}

	bool SetColor(const UStruct* Type, void* Container, const TCHAR* Name, const FLinearColor& C)
	{
		FStructProperty* P = Type ? CastField<FStructProperty>(Type->FindPropertyByName(Name)) : nullptr;
		if (!P) { return false; }
		void* Value = P->ContainerPtrToValuePtr<void>(Container);
		if (P->Struct == TBaseStructure<FLinearColor>::Get()) { *static_cast<FLinearColor*>(Value) = C; return true; }
		if (P->Struct == TBaseStructure<FColor>::Get()) { *static_cast<FColor*>(Value) = C.ToFColor(true); return true; }
		return false;
	}

	bool SetNumber(UObject* O, const TCHAR* Name, double V) { return O && SetNumber(O->GetClass(), O, Name, V); }
	bool SetBool(UObject* O, const TCHAR* Name, bool V) { return O && SetBool(O->GetClass(), O, Name, V); }
	bool SetColor(UObject* O, const TCHAR* Name, const FLinearColor& C) { return O && SetColor(O->GetClass(), O, Name, C); }

	// Lights that glow in the haze (volumetric fog) like the reference's floods and beacons.
	void Scatter(ULightComponent* L, float Intensity)
	{
		if (L) { L->SetVolumetricScatteringIntensity(Intensity); }
	}

	// A local fog volume is a sphere of this radius at scale 1 (engine assumption; tune VapourRadiusM on the Mac).
	constexpr double LocalFogUnitRadiusCm = 500.0;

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
	L.bVolumetricFog = Flag(Sky, TEXT("volumetricFog"), L.bVolumetricFog);
	L.VolumetricScattering = Num(Sky, TEXT("volumetricScattering"), L.VolumetricScattering);
	L.VolumetricExtinctionScale = Num(Sky, TEXT("volumetricExtinctionScale"), L.VolumetricExtinctionScale);
	L.VolumetricAlbedo = Color(Sky, TEXT("volumetricAlbedo"), L.VolumetricAlbedo);
	L.FilmGrain = Num(Post, TEXT("filmGrain"), L.FilmGrain);
	L.Vignette = Num(Post, TEXT("vignette"), L.Vignette);
	L.ChromaticAberration = Num(Post, TEXT("chromaticAberration"), L.ChromaticAberration);
	L.LocalExposureHighlights = Num(Post, TEXT("localExposureHighlights"), L.LocalExposureHighlights);
	L.LocalExposureShadows = Num(Post, TEXT("localExposureShadows"), L.LocalExposureShadows);
	L.GroundColor = Color(Ground, TEXT("color"), L.GroundColor);
	L.GroundRoughness = Num(Ground, TEXT("roughness"), L.GroundRoughness);
	L.ApronRadiusM = Num(Ground, TEXT("apronRadiusM"), L.ApronRadiusM);
	L.GroundWetness = Num(Ground, TEXT("wetness"), L.GroundWetness);
	L.GroundPuddles = Num(Ground, TEXT("puddles"), L.GroundPuddles);
	L.bStacksOnEveryPad = Flag(Stacks, TEXT("onEveryPad"), L.bStacksOnEveryPad);
	L.bSkipFlownPad = Flag(Stacks, TEXT("skipFlownPad"), L.bSkipFlownPad);
	L.bVapour = Flag(Stacks, TEXT("vapour"), L.bVapour);
	L.bUseImportedMeshes = Flag(Stacks, TEXT("useImportedMeshes"), L.bUseImportedMeshes);
	L.VapourRadiusM = Num(Stacks, TEXT("vapourRadiusM"), L.VapourRadiusM);
	L.VapourDensity = Num(Stacks, TEXT("vapourDensity"), L.VapourDensity);
	L.WorkColor = Color(Tl, TEXT("workColor"), L.WorkColor);
	L.WorkSpacingM = FMath::Max(5.f, Num(Tl, TEXT("workSpacingM"), L.WorkSpacingM));
	L.WorkIntensityCd = Num(Tl, TEXT("workIntensityCd"), L.WorkIntensityCd);
	L.WorkRadiusM = Num(Tl, TEXT("workRadiusM"), L.WorkRadiusM);
	L.BeaconColor = Color(Tl, TEXT("beaconColor"), L.BeaconColor);
	L.BeaconBlinkHz = Num(Tl, TEXT("beaconBlinkHz"), L.BeaconBlinkHz);
	L.BeaconIntensityCd = Num(Tl, TEXT("beaconIntensityCd"), L.BeaconIntensityCd);
	L.FloodIntensityCd = Num(Tl, TEXT("floodIntensityCd"), L.FloodIntensityCd);
	L.FloodRadiusM = Num(Tl, TEXT("floodRadiusM"), L.FloodRadiusM);
	L.LightScattering = Num(Tl, TEXT("volumetricScattering"), L.LightScattering);
	L.bFloodShadows = Flag(Tl, TEXT("floodShadows"), L.bFloodShadows);
	L.bCornerLights = Flag(Tl, TEXT("cornerLights"), L.bCornerLights);
	L.TowerWidthM = Num(Tl, TEXT("towerWidthM"), L.TowerWidthM);
	L.BeaconEveryM = Num(Tl, TEXT("beaconEveryM"), L.BeaconEveryM);
	L.AvenueOffsetM = Num(Av, TEXT("offsetM"), L.AvenueOffsetM);
	L.AvenueWidthM = Num(Av, TEXT("widthM"), L.AvenueWidthM);
	L.AvenueOverhangM = Num(Av, TEXT("overhangM"), L.AvenueOverhangM);
	L.EdgeLightColor = Color(Av, TEXT("edgeLightColor"), L.EdgeLightColor);
	L.EdgeLightSpacingM = FMath::Max(2.f, Num(Av, TEXT("edgeLightSpacingM"), L.EdgeLightSpacingM));
	L.CentreLineColor = Color(Av, TEXT("centreLineColor"), L.CentreLineColor);
	L.CentreDashM = FMath::Max(0.5f, Num(Av, TEXT("centreDashM"), L.CentreDashM));
	L.CentreGapM = FMath::Max(0.5f, Num(Av, TEXT("centreGapM"), L.CentreGapM));
	L.AvenueWetness = Num(Av, TEXT("wetness"), L.AvenueWetness);
	L.AvenuePuddles = Num(Av, TEXT("puddles"), L.AvenuePuddles);
	L.bAvenue = Flag(Av, TEXT("enabled"), L.bAvenue);
	L.VehiclesPerPad = FMath::Max(0, static_cast<int32>(Num(Sv, TEXT("perPad"), static_cast<float>(L.VehiclesPerPad))));
	L.HeadlightColor = Color(Sv, TEXT("headlightColor"), L.HeadlightColor);
	L.bTransporter = Flag(Tr, TEXT("enabled"), L.bTransporter);
	L.TransporterSpeedMs = Num(Tr, TEXT("speedMs"), L.TransporterSpeedMs);
	L.TransporterLightColor = Color(Tr, TEXT("lightColor"), L.TransporterLightColor);
	const TSharedPtr<FJsonObject> Ls = Obj(J, TEXT("launchSteam"));
	L.bLaunchSteam = Flag(Ls, TEXT("enabled"), L.bLaunchSteam);
	L.LaunchSteamVolumes = FMath::Clamp(static_cast<int32>(Num(Ls, TEXT("volumes"), static_cast<float>(L.LaunchSteamVolumes))), 0, 32);
	L.LaunchSteamRadiusM = Num(Ls, TEXT("radiusM"), L.LaunchSteamRadiusM);
	L.LaunchSteamSpreadM = Num(Ls, TEXT("spreadM"), L.LaunchSteamSpreadM);
	L.LaunchSteamGrowS = FMath::Max(0.5f, Num(Ls, TEXT("growS"), L.LaunchSteamGrowS));
	L.LaunchSteamDensity = Num(Ls, TEXT("density"), L.LaunchSteamDensity);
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

UMaterialInterface* ASpaceportLookActor::LookMaterialOrNull(const TCHAR* Name) const
{
	const FString Path = FString(SpaceportLookPrivate::LookMaterialDir) + Name + TEXT(".") + Name;
	return LoadObject<UMaterialInterface>(nullptr, *Path);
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
	SpaceportLookPrivate::Scatter(L, Look.LightScattering);
	L->RegisterComponent();
	return L;
}

bool ASpaceportLookActor::AddVehicleMesh(USceneComponent* Parent, const FVector& BaseCm, const TCHAR* MeshPath, double HeightM)
{
	// The detailed imported model (tools/unreal/import_vehicles.py) scaled to the real height, as the pawn does.
	UStaticMesh* Mesh = Look.bUseImportedMeshes ? LoadObject<UStaticMesh>(nullptr, MeshPath) : nullptr;
	if (!Mesh) { return false; }
	const FBox Box = Mesh->GetBoundingBox();
	const double ModelH = FMath::Max(1.0, Box.Max.Z - Box.Min.Z);
	const double S = HeightM * 100.0 / ModelH;
	UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(this);
	C->SetupAttachment(Parent);
	C->SetStaticMesh(Mesh);
	C->SetRelativeScale3D(FVector(S));
	C->SetRelativeLocation(BaseCm + FVector(0, 0, -Box.Min.Z * S));
	C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	C->RegisterComponent();
	StackStaticMeshes.Add(C);
	return true;
}

void ASpaceportLookActor::AddStack(USceneComponent* Parent, const FVector& BaseCm, bool bVapourHere)
{
	// A full stack: Super Heavy with the ship on top. The imported models when present, else the procedural
	// meshes the pawn falls back to, in the look's stainless steel.
	const FlightCore::FVehicleConstants& Booster = FlightCore::GetVehicle(FlightCore::EVehicle::Booster);
	const FlightCore::FVehicleConstants& Ship = FlightCore::GetVehicle(FlightCore::EVehicle::Ship);
	const FVector ShipBaseCm = BaseCm + FVector(0.0, 0.0, Booster.Height * 100.0);
	UMaterialInterface* Stainless = LookMaterialOrNull(TEXT("M_LookStainless"));
	if (!AddVehicleMesh(Parent, BaseCm, TEXT("/Game/Vehicles/SM_SuperHeavy.SM_SuperHeavy"), Booster.Height))
	{
		UProceduralMeshComponent* B = NewObject<UProceduralMeshComponent>(this);
		B->SetupAttachment(Parent);
		B->SetRelativeLocation(BaseCm);
		B->RegisterComponent();
		VehicleMeshBuilder::BuildSuperHeavy(B, Booster.Height, Booster.Diameter);
		if (Stainless) { B->SetMaterial(0, Stainless); }
		StackMeshes.Add(B);
	}
	if (!AddVehicleMesh(Parent, ShipBaseCm, TEXT("/Game/Vehicles/SM_Starship.SM_Starship"), Ship.Height))
	{
		UProceduralMeshComponent* S = NewObject<UProceduralMeshComponent>(this);
		S->SetupAttachment(Parent);
		S->SetRelativeLocation(ShipBaseCm);
		S->RegisterComponent();
		VehicleMeshBuilder::BuildStarship(S, Ship.Height, Ship.Diameter);
		if (Stainless) { S->SetMaterial(0, Stainless); }
		StackMeshes.Add(S);
	}
	++StacksBuilt;

	if (!bVapourHere) { return; }
	// Cryogenic venting at the booster's top and the ship's quick disconnect, as in the reference.
	for (const double ZM : { Booster.Height - 2.0, Booster.Height + 8.0 })
	{
		AddVapour(Parent, BaseCm + FVector(650.0, 0.0, ZM * 100.0));
	}
}

USceneComponent* ASpaceportLookActor::MakeFogVolume(USceneComponent* Parent, const FVector& LocCm, double RadiusM, float Density)
{
	using namespace SpaceportLookPrivate;
	// Real volumetric vapour and steam: a local fog volume (UE 5.3+), lit by the sun and the floods. Created by
	// class name so this compiles on engines without it; there it returns null.
	UClass* FogClass = FindObject<UClass>(nullptr, TEXT("/Script/Engine.LocalFogVolumeComponent"));
	if (!FogClass) { return nullptr; }
	USceneComponent* V = NewObject<USceneComponent>(this, FogClass);
	V->SetupAttachment(Parent);
	V->SetRelativeLocation(LocCm);
	V->SetRelativeScale3D(FVector(RadiusM * 100.0 / LocalFogUnitRadiusCm));
	SetNumber(V, TEXT("RadialFogExtinction"), Density);
	SetNumber(V, TEXT("HeightFogExtinction"), 0.0);
	SetNumber(V, TEXT("FogPhaseG"), Look.VolumetricScattering);
	SetColor(V, TEXT("FogAlbedo"), FLinearColor(0.95f, 0.96f, 0.98f));
	V->RegisterComponent();
	return V;
}

void ASpaceportLookActor::AddVapour(USceneComponent* Parent, const FVector& LocCm)
{
	if (USceneComponent* V = MakeFogVolume(Parent, LocCm, Look.VapourRadiusM, Look.VapourDensity))
	{
		V->SetRelativeScale3D(V->GetRelativeScale3D() * FVector(1.6, 1.0, 1.0));
		VapourVolumes.Add(V);
		return;
	}
	UStaticMesh* Sphere = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Sphere.Sphere"));
	UMaterialInterface* Vapour = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Materials/Look/M_LookVapor.M_LookVapor"));
	if (!Sphere || !Vapour) { return; }
	UStaticMeshComponent* Puff = NewObject<UStaticMeshComponent>(this);
	Puff->SetupAttachment(Parent);
	Puff->SetStaticMesh(Sphere);
	Puff->SetMaterial(0, Vapour);
	Puff->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Puff->SetCastShadow(false);
	Puff->SetRelativeLocation(LocCm);
	Puff->SetRelativeScale3D(FVector(0.12, 0.08, 0.08));
	Puff->RegisterComponent();
	VapourPuffs.Add(Puff);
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
	// The photoreal materials take Wetness and PuddleAmount; the engine fallback takes a flat Color.
	auto WetSurface = [this](const TCHAR* Name, float Wetness, float Puddles) -> UMaterialInstanceDynamic*
	{
		UMaterialInterface* Real = LookMaterialOrNull(Name);
		UMaterialInstanceDynamic* Mid = UMaterialInstanceDynamic::Create(Real ? Real : LookMaterial(Name), this);
		if (!Mid) { return nullptr; }
		if (Real)
		{
			Mid->SetScalarParameterValue(TEXT("Wetness"), Wetness);
			Mid->SetScalarParameterValue(TEXT("PuddleAmount"), Puddles);
		}
		else
		{
			Mid->SetVectorParameterValue(TEXT("Color"), Look.GroundColor);
			Mid->SetScalarParameterValue(TEXT("Roughness"), Look.GroundRoughness);
		}
		Mids.Add(Mid);
		return Mid;
	};
	UMaterialInstanceDynamic* Wet = WetSurface(TEXT("M_LookWetGround"), Look.GroundWetness, Look.GroundPuddles);
	UMaterialInstanceDynamic* Asphalt = WetSurface(TEXT("M_LookWetAsphalt"), Look.AvenueWetness, Look.AvenuePuddles);
	UInstancedStaticMeshComponent* Aprons = MakeInstanced(Cylinder, Wet);
	for (const FPadInfo& P : Site.Pads)
	{
		// The engine cylinder is 100 cm wide and 100 cm tall.
		Aprons->AddInstance(FTransform(FRotator::ZeroRotator, FVector(P.LocalM.X, P.LocalM.Y, 0.0) * 100.0 + FVector(0, 0, -45.0),
			FVector(Look.ApronRadiusM * 2.0, Look.ApronRadiusM * 2.0, 0.1)));
	}
	FlownPadCm = FVector::ZeroVector;
	for (const FPadInfo& P : Site.Pads)
	{
		if (P.Id == FlownPadId) { FlownPadCm = FVector(P.LocalM.X * 100.0, P.LocalM.Y * 100.0, 0.0); }
	}
	UInstancedStaticMeshComponent* Road = MakeInstanced(Cube, Asphalt ? Asphalt : Wet);
	if (Look.bAvenue) Road->AddInstance(FTransform(AvenueRot, AvenueStartCm + Dir * (AvenueLengthCm * 0.5) + FVector(0, 0, -40.0),
		FVector(AvenueLengthCm / 100.0, Look.AvenueWidthM, 0.1)));

	// --- Avenue lights: blue edge studs and a dashed amber centre line (emissive, one draw call each).
	UInstancedStaticMeshComponent* Edge = MakeInstanced(Cube, Emissive(Look.EdgeLightColor, 60.f));
	const double Half = Look.AvenueWidthM * 50.0;
	const double AvenueLightsCm = Look.bAvenue ? AvenueLengthCm : -1.0;  // the avenue can be off (launch_golden)
	for (double T = 0.0; T <= AvenueLightsCm + 1.0; T += Look.EdgeLightSpacingM * 100.0)
	{
		for (const double Side : { -1.0, 1.0 })
		{
			Edge->AddInstance(FTransform(AvenueRot, AvenueStartCm + Dir * T + Nrm * (Half * Side) + FVector(0, 0, 15.0), FVector(0.4, 0.4, 0.3)));
		}
	}
	UInstancedStaticMeshComponent* Centre = MakeInstanced(Cube, Emissive(Look.CentreLineColor, 8.f));
	for (double T = 0.0; T + Look.CentreDashM * 100.0 <= AvenueLightsCm; T += (Look.CentreDashM + Look.CentreGapM) * 100.0)
	{
		Centre->AddInstance(FTransform(AvenueRot, AvenueStartCm + Dir * (T + Look.CentreDashM * 50.0) + FVector(0, 0, -28.0),
			FVector(Look.CentreDashM, 0.3, 0.05)));
	}

	// --- Stacks, tower lights, service vehicles.
	UInstancedStaticMeshComponent* Work = MakeInstanced(Cube, Emissive(Look.WorkColor, 40.f));
	BeaconMid = Emissive(Look.BeaconColor, 80.f);
	UInstancedStaticMeshComponent* Beacons = MakeInstanced(Cube, BeaconMid);
	UInstancedStaticMeshComponent* Trucks = MakeInstanced(Cube, LookMaterial(TEXT("M_LookTowerSteel")));
	UInstancedStaticMeshComponent* Headlights = MakeInstanced(Cube, Emissive(Look.HeadlightColor, 30.f));
	for (const FPadInfo& P : Site.Pads)
	{
		const FVector PadCm(P.LocalM.X * 100.0, P.LocalM.Y * 100.0, 0.0);
		const bool bStack = Look.bStacksOnEveryPad && !(Look.bSkipFlownPad && P.Id == FlownPadId);
		if (bStack) { AddStack(Root, PadCm, Look.bVapour); }
		if (P.bHasTower)
		{
			const FVector TowerCm(P.TowerLocalM.X * 100.0, P.TowerLocalM.Y * 100.0, 0.0);
			// Same placement as tools/verify/site_look.py: the four corners (or the centre column) every WorkSpacingM.
			const double HalfW = Look.TowerWidthM * 50.0;
			const TArray<FVector> Corners = Look.bCornerLights
				? TArray<FVector>{ FVector(HalfW, HalfW, 0), FVector(-HalfW, HalfW, 0), FVector(HalfW, -HalfW, 0), FVector(-HalfW, -HalfW, 0) }
				: TArray<FVector>{ FVector::ZeroVector };
			for (double H = 20.0; H <= P.TowerHeightM - 10.0; H += Look.WorkSpacingM)
			{
				for (const FVector& C : Corners)
				{
					Work->AddInstance(FTransform(FRotator::ZeroRotator, TowerCm + C + FVector(0, 0, H * 100.0), FVector(0.6, 0.6, 0.4)));
				}
			}
			// Red obstruction beacons on the corners up the tower (emissive only; they blink with the top beacon).
			if (Look.bCornerLights && Look.BeaconEveryM > 0.f)
			{
				for (double H = Look.BeaconEveryM; H < P.TowerHeightM - 5.0; H += Look.BeaconEveryM)
				{
					for (const FVector& C : Corners)
					{
						Beacons->AddInstance(FTransform(FRotator::ZeroRotator, TowerCm + C * 1.05 + FVector(0, 0, H * 100.0), FVector(0.5, 0.5, 0.5)));
					}
				}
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
			// Shadows through the haze give the light shafts between towers and stacks seen in the reference.
			Flood->SetCastShadows(Look.bFloodShadows);
			SpaceportLookPrivate::SetBool(Flood, TEXT("bCastVolumetricShadow"), Look.bFloodShadows);
			SpaceportLookPrivate::Scatter(Flood, Look.LightScattering);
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
	if (Look.bTransporter && Look.bAvenue && AvenueLengthCm > 0.0)
	{
		Transporter = NewObject<USceneComponent>(this);
		Transporter->SetupAttachment(Root);
		Transporter->SetRelativeLocation(AvenueStartCm + AvenueDir * (0.5 * AvenueLengthCm));
		Transporter->RegisterComponent();
		UStaticMeshComponent* Deck = NewObject<UStaticMeshComponent>(this);
		Deck->SetupAttachment(Transporter);
		Deck->SetStaticMesh(Cube);
		Deck->SetMaterial(0, LookMaterial(TEXT("M_LookTowerSteel")));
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
		SpaceportLookPrivate::Scatter(Glow, Look.LightScattering);
		Glow->RegisterComponent();
	}
	// --- Launch steam around the flown pad, hidden until the deluge starts (grown in Tick).
	if (Look.bLaunchSteam && !FlownPadId.IsEmpty())
	{
		for (int32 I = 0; I < Look.LaunchSteamVolumes; ++I)
		{
			const double A = 2.0 * PI * (I + 0.5) / FMath::Max(1, Look.LaunchSteamVolumes);
			const FVector Dir(FMath::Cos(A), FMath::Sin(A), 0.0);
			if (USceneComponent* V = MakeFogVolume(Root, FlownPadCm, Look.LaunchSteamRadiusM, Look.LaunchSteamDensity))
			{
				V->SetVisibility(false);
				SteamVolumes.Add(V);
				SteamDirs.Add(Dir);
			}
		}
	}
	UE_LOG(LogStarship, Log, TEXT("Site look: %s dressed with %d stacks (transporter included, %d imported meshes), %d vapour volumes, avenue %.0f m"),
		*Site.Id, StacksBuilt, StackStaticMeshes.Num(), VapourVolumes.Num(), AvenueLengthCm / 100.0);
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
	TickLaunchSteam();
	const double VolScale = Look.VapourRadiusM * 100.0 / SpaceportLookPrivate::LocalFogUnitRadiusCm;
	for (int32 I = 0; I < VapourVolumes.Num(); ++I)
	{
		const double S = VolScale * (1.0 + 0.15 * FMath::Sin(TransporterTimeS * 0.9 + I * 1.7));
		VapourVolumes[I]->SetRelativeScale3D(FVector(S * 1.6, S, S));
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

void ASpaceportLookActor::TickLaunchSteam()
{
	if (SteamVolumes.Num() == 0) { return; }
	// Follows the flight's own deluge state, so it lines up with ignition in every render shot (fast-forwards
	// and slow motion included): steam appears with the deluge and rolls outward over LaunchSteamGrowS.
	const AStarshipPawn* Vessel = nullptr;
	for (TActorIterator<AStarshipPawn> It(GetWorld()); It; ++It) { Vessel = *It; break; }
	const FlightCore::FFlightSession* Session = Vessel ? Vessel->GetSession() : nullptr;
	if (!Session) { return; }
	const FlightCore::FLaunchPadState& Pad = Session->GetPadState();
	const double Since = Pad.DelugeStartTimeS >= 0.0 ? Session->GetTime() - Pad.DelugeStartTimeS : -1.0;
	const double Grow = Since < 0.0 ? 0.0 : FMath::Clamp(Since / Look.LaunchSteamGrowS, 0.0, 1.0);
	// Rises fast and eases out, like a steam cloud pushed by the plume.
	const double G = 1.0 - (1.0 - Grow) * (1.0 - Grow);
	const double Strength = FMath::Max(Pad.DelugeIntensity, Grow > 0.0 ? 0.6 : 0.0);
	for (int32 I = 0; I < SteamVolumes.Num(); ++I)
	{
		USceneComponent* V = SteamVolumes[I];
		if (!V) { continue; }
		const bool bOn = Grow > 0.0 && Strength > 0.01;
		V->SetVisibility(bOn);
		if (!bOn) { continue; }
		const double Jitter = 0.8 + 0.4 * FMath::Frac(FMath::Sin(I * 12.9898) * 43758.5453);
		const double R = Look.LaunchSteamRadiusM * (0.3 + 0.7 * G) * Jitter * Strength;
		const double Out = Look.LaunchSteamSpreadM * (0.15 + 0.85 * G) * Jitter;
		V->SetRelativeLocation(FlownPadCm + SteamDirs[I] * (Out * 100.0) + FVector(0, 0, R * 55.0));
		V->SetRelativeScale3D(FVector(1.3, 1.3, 0.8) * (R * 100.0 / SpaceportLookPrivate::LocalFogUnitRadiusCm));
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
			SpaceportLookPrivate::Scatter(Sun, 1.f);
			// The sky atmosphere reddens and dims a low sun physically when this light drives it.
			if (UDirectionalLightComponent* Dir = Cast<UDirectionalLightComponent>(Sun)) { Dir->SetAtmosphereSunLight(true); }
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
			// Volumetric fog: the haze that makes the floods glow and cast shafts.
			Fog->SetVolumetricFog(Look.bVolumetricFog);
			SpaceportLookPrivate::SetNumber(Fog, TEXT("VolumetricFogScatteringDistribution"), Look.VolumetricScattering);
			SpaceportLookPrivate::SetNumber(Fog, TEXT("VolumetricFogExtinctionScale"), Look.VolumetricExtinctionScale);
			SpaceportLookPrivate::SetColor(Fog, TEXT("VolumetricFogAlbedo"), Look.VolumetricAlbedo);
			Fog->MarkRenderStateDirty();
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
		// Lens and film: grain, vignette, slight fringing, and local exposure that holds the lights' detail.
		UScriptStruct* PPS = FPostProcessSettings::StaticStruct();
		SpaceportLookPrivate::SetNumber(PPS, &S, TEXT("FilmGrainIntensity"), Look.FilmGrain);
		SpaceportLookPrivate::SetNumber(PPS, &S, TEXT("VignetteIntensity"), Look.Vignette);
		SpaceportLookPrivate::SetNumber(PPS, &S, TEXT("SceneFringeIntensity"), Look.ChromaticAberration);
		SpaceportLookPrivate::SetNumber(PPS, &S, TEXT("LocalExposureHighlightContrastScale"), Look.LocalExposureHighlights);
		SpaceportLookPrivate::SetNumber(PPS, &S, TEXT("LocalExposureShadowContrastScale"), Look.LocalExposureShadows);
	}
}
