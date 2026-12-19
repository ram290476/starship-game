#include "SiteData.h"
#include "StarshipLanding.h"
#include "Dom/JsonObject.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "HAL/FileManager.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

namespace SiteDataPrivate
{
	// Mean Earth radius, the same value the web build uses for local coordinates.
	constexpr double EarthRadiusM = 6371000.0;

	TSharedPtr<FJsonObject> LoadJson(const FString& Path)
	{
		FString Text;
		if (!FFileHelper::LoadFileToString(Text, *Path))
		{
			UE_LOG(LogStarship, Warning, TEXT("Missing data file %s"), *Path);
			return nullptr;
		}
		TSharedPtr<FJsonObject> Obj;
		const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(Text);
		if (!FJsonSerializer::Deserialize(Reader, Obj) || !Obj.IsValid())
		{
			UE_LOG(LogStarship, Error, TEXT("Could not parse %s"), *Path);
			return nullptr;
		}
		return Obj;
	}

	// A position is either {lat, lon, source} or schematic {x, z, note} in metres (z south).
	FVector2D ReadPosition(const TSharedPtr<FJsonObject>& Origin, const TSharedPtr<FJsonObject>& P)
	{
		if (!P.IsValid()) { return FVector2D::ZeroVector; }
		if (P->HasField(TEXT("lat")) && Origin.IsValid() && Origin->HasField(TEXT("lat")))
		{
			return FSiteDatabase::LatLonToLocalM(Origin->GetNumberField(TEXT("lat")), Origin->GetNumberField(TEXT("lon")),
				P->GetNumberField(TEXT("lat")), P->GetNumberField(TEXT("lon")));
		}
		return FVector2D(P->GetNumberField(TEXT("x")), P->GetNumberField(TEXT("z")));
	}

	FString StringOr(const TSharedPtr<FJsonObject>& O, const TCHAR* Field)
	{
		FString Out;
		if (O.IsValid()) { O->TryGetStringField(Field, Out); }
		return Out;
	}

	bool BoolOr(const TSharedPtr<FJsonObject>& O, const TCHAR* Field)
	{
		bool bOut = false;
		if (O.IsValid()) { O->TryGetBoolField(Field, bOut); }
		return bOut;
	}
}

FVector2D FSiteDatabase::LatLonToLocalM(double OriginLat, double OriginLon, double Lat, double Lon)
{
	const double DegToRad = UE_DOUBLE_PI / 180.0;
	const double East = (Lon - OriginLon) * DegToRad * FMath::Cos(OriginLat * DegToRad) * SiteDataPrivate::EarthRadiusM;
	const double North = (Lat - OriginLat) * DegToRad * SiteDataPrivate::EarthRadiusM;
	return FVector2D(East, -North);
}

const FSiteDatabase& FSiteDatabase::Get()
{
	static FSiteDatabase Db;
	static bool bLoaded = false;
	if (!bLoaded) { Db.Load(); bLoaded = true; }
	return Db;
}

const FSiteInfo* FSiteDatabase::FindSite(const FString& Id) const
{
	return Sites.FindByPredicate([&Id](const FSiteInfo& S) { return S.Id == Id; });
}

const FDestinationInfo* FSiteDatabase::FindDestination(const FString& Body) const
{
	return Destinations.FindByPredicate([&Body](const FDestinationInfo& D) { return D.Body == Body; });
}

const FMissionInfo* FSiteDatabase::FindMission(const FString& Id) const
{
	return Missions.FindByPredicate([&Id](const FMissionInfo& M) { return M.Id == Id; });
}

void FSiteDatabase::Load()
{
	using namespace SiteDataPrivate;
	const FString Dir = FPaths::ProjectContentDir() / TEXT("Data");
	if (const TSharedPtr<FJsonObject> Root = LoadJson(Dir / TEXT("Sites.json")))
	{
		for (const TSharedPtr<FJsonValue>& SV : Root->GetArrayField(TEXT("sites")))
		{
			const TSharedPtr<FJsonObject> SO = SV->AsObject();
			FSiteInfo Site;
			Site.Id = StringOr(SO, TEXT("id"));
			Site.Name = StringOr(SO, TEXT("name"));
			Site.bFictional = BoolOr(SO, TEXT("fictional"));
			Site.bHypothetical = BoolOr(SO, TEXT("hypothetical"));
			Site.bPlanned = BoolOr(SO, TEXT("planned"));
			Site.Note = StringOr(SO, TEXT("fictionalNote"));
			Site.Level = StringOr(SO, TEXT("level"));
			Site.TerrainId = StringOr(SO, TEXT("terrainId"));
			// origin is null for schematic-only (fictional) sites.
			const TSharedPtr<FJsonObject>* OriginPtr = nullptr;
			const TSharedPtr<FJsonObject> Origin = SO->TryGetObjectField(TEXT("origin"), OriginPtr) && OriginPtr ? *OriginPtr : nullptr;
			for (const TSharedPtr<FJsonValue>& PV : SO->GetArrayField(TEXT("pads")))
			{
				const TSharedPtr<FJsonObject> PO = PV->AsObject();
				FPadInfo Pad;
				Pad.Id = StringOr(PO, TEXT("id"));
				Pad.Name = StringOr(PO, TEXT("name"));
				const TSharedPtr<FJsonObject>* PosPtr = nullptr;
				Pad.LocalM = PO->TryGetObjectField(TEXT("position"), PosPtr) && PosPtr ? ReadPosition(Origin, *PosPtr) : FVector2D::ZeroVector;
				const TSharedPtr<FJsonObject>* Tower = nullptr;
				if (PO->TryGetObjectField(TEXT("tower"), Tower) && Tower && Tower->IsValid())
				{
					Pad.bHasTower = true;
					const TSharedPtr<FJsonObject>* TowerPos = nullptr;
					Pad.TowerLocalM = (*Tower)->TryGetObjectField(TEXT("position"), TowerPos) && TowerPos ? ReadPosition(Origin, *TowerPos) : Pad.LocalM;
					Pad.TowerHeightM = static_cast<float>((*Tower)->GetNumberField(TEXT("heightM")));
				}
				Pad.bShipCatch = Pad.bHasTower && !StringOr(PO, TEXT("shipCatchSource")).IsEmpty();
				Pad.Status = StringOr(PO, TEXT("status"));
				Pad.Source = StringOr(PO, TEXT("statusSource"));
				Pad.TowerVariant = StringOr(PO, TEXT("towerVariant"));
				Pad.MountVariant = StringOr(PO, TEXT("mountVariant"));
				Pad.PadStyle = StringOr(PO, TEXT("padStyle"));
				double WearVal = 0.0;
				if (PO->TryGetNumberField(TEXT("wear"), WearVal))
				{
					Pad.Wear = FMath::Clamp(static_cast<float>(WearVal), 0.f, 1.f);
				}
				Pad.OpsStatus = StringOr(PO, TEXT("opsStatus"));
				Pad.bFuturePad = BoolOr(PO, TEXT("futurePad"));
				const TSharedPtr<FJsonObject>* PadFarm = nullptr;
				if (PO->TryGetObjectField(TEXT("tankFarm"), PadFarm) && PadFarm && PadFarm->IsValid())
				{
					Pad.bHasTankFarm = true;
					Pad.TankFarmLocalM = ReadPosition(Origin, *PadFarm);
				}
				Site.Pads.Add(Pad);
			}
			const TSharedPtr<FJsonObject>* TankPtr = nullptr;
			if (SO->TryGetObjectField(TEXT("tankFarm"), TankPtr) && TankPtr && TankPtr->IsValid())
			{
				Site.bHasTankFarm = true;
				Site.TankFarmLocalM = ReadPosition(Origin, *TankPtr);
			}
			const TSharedPtr<FJsonObject>* ProdPtr = nullptr;
			if (SO->TryGetObjectField(TEXT("productionSite"), ProdPtr) && ProdPtr && ProdPtr->IsValid())
			{
				Site.bHasProductionSite = true;
				Site.ProductionSiteLocalM = ReadPosition(Origin, *ProdPtr);
			}
			const TArray<TSharedPtr<FJsonValue>>* Bays = nullptr;
			if (SO->TryGetArrayField(TEXT("gigabays"), Bays))
			{
				for (const TSharedPtr<FJsonValue>& BV : *Bays)
				{
					const TSharedPtr<FJsonObject> BO = BV->AsObject();
					FGigabayInfo Bay;
					Bay.Id = StringOr(BO, TEXT("id"));
					Bay.Name = StringOr(BO, TEXT("name"));
					Bay.bOnTile = BoolOr(BO, TEXT("onTile"));
					Bay.Status = StringOr(BO, TEXT("status"));
					double H = 0.0;
					if (BO.IsValid() && BO->TryGetNumberField(TEXT("heightM"), H)) { Bay.HeightM = static_cast<float>(H); }
					const TSharedPtr<FJsonObject>* BayPos = nullptr;
					if (Bay.bOnTile && BO->TryGetObjectField(TEXT("position"), BayPos) && BayPos && BayPos->IsValid())
					{
						Bay.LocalM = ReadPosition(Origin, *BayPos);
					}
					Site.Gigabays.Add(Bay);
				}
			}
			const TArray<TSharedPtr<FJsonValue>>* Src = nullptr;
			if (SO->TryGetArrayField(TEXT("sources"), Src))
			{
				for (const TSharedPtr<FJsonValue>& V : *Src) { Site.Sources.Add(V->AsString()); }
			}
			Sites.Add(Site);
		}
		for (const TSharedPtr<FJsonValue>& DV : Root->GetArrayField(TEXT("destinations")))
		{
			const TSharedPtr<FJsonObject> DO = DV->AsObject();
			FDestinationInfo D;
			D.Body = StringOr(DO, TEXT("body"));
			D.Name = StringOr(DO, TEXT("name"));
			D.Level = StringOr(DO, TEXT("level"));
			D.TerrainId = StringOr(DO, TEXT("terrainId"));
			D.Note = StringOr(DO, TEXT("note"));
			Destinations.Add(D);
		}
	}

	// Mission catalogue (display text and sources; the numbers live in FlightCore::MissionCore).
	if (const TSharedPtr<FJsonObject> MRoot = LoadJson(Dir / TEXT("Missions.json")))
	{
		for (const TSharedPtr<FJsonValue>& MV : MRoot->GetArrayField(TEXT("missions")))
		{
			const TSharedPtr<FJsonObject> MO = MV->AsObject();
			FMissionInfo M;
			M.Id = StringOr(MO, TEXT("id"));
			M.Name = StringOr(MO, TEXT("name"));
			M.Status = StringOr(MO, TEXT("status"));
			M.Destination = StringOr(MO, TEXT("destination"));
			const TArray<TSharedPtr<FJsonValue>>* Arr = nullptr;
			if (MO->TryGetArrayField(TEXT("facts"), Arr) && Arr->Num() > 0) { M.Fact = (*Arr)[0]->AsString(); }
			if (MO->TryGetArrayField(TEXT("preferredSites"), Arr)) { for (const TSharedPtr<FJsonValue>& V : *Arr) { M.PreferredSites.Add(V->AsString()); } }
			if (MO->TryGetArrayField(TEXT("sources"), Arr)) { for (const TSharedPtr<FJsonValue>& V : *Arr) { M.Sources.Add(V->AsString()); } }
			Missions.Add(M);
		}
	}

	// Credits screen: built from the media manifest (tools/media/fetch_media.py writes it).
	if (const TSharedPtr<FJsonObject> M = LoadJson(Dir / TEXT("MediaManifest.json")))
	{
		for (const TSharedPtr<FJsonValue>& IV : M->GetArrayField(TEXT("items")))
		{
			const TSharedPtr<FJsonObject> IO = IV->AsObject();
			FCreditLine C;
			C.Title = StringOr(IO, TEXT("title"));
			C.Credit = StringOr(IO, TEXT("credit"));
			C.License = StringOr(IO, TEXT("license"));
			C.Url = StringOr(IO, TEXT("page_url"));
			C.bNonCommercial = BoolOr(IO, TEXT("noncommercial"));
			C.bDownloaded = BoolOr(IO, TEXT("downloaded"));
			Credits.Add(C);
		}
	}
	// Terrain credits (public domain, CC0) from the files tools/terrain writes.
	TArray<FString> TerrainFiles;
	IFileManager::Get().FindFiles(TerrainFiles, *(Dir / TEXT("Terrain") / TEXT("*.json")), true, false);
	TerrainFiles.Sort();
	for (const FString& F : TerrainFiles)
	{
		const TSharedPtr<FJsonObject> T = LoadJson(Dir / TEXT("Terrain") / F);
		const TSharedPtr<FJsonObject>* Sources = nullptr;
		if (!T.IsValid() || !T->TryGetObjectField(TEXT("sources"), Sources)) { continue; }
		for (const auto& Pair : (*Sources)->Values)
		{
			const TSharedPtr<FJsonObject> SO = Pair.Value->AsObject();
			FCreditLine C;
			C.Title = FString::Printf(TEXT("Terrain %s (%s): %s"), *StringOr(T, TEXT("id")), *Pair.Key, *StringOr(SO, TEXT("name")));
			C.Credit = StringOr(SO, TEXT("credit"));
			C.License = StringOr(SO, TEXT("license"));
			C.Url = StringOr(SO, TEXT("url"));
			C.bNonCommercial = !BoolOr(SO, TEXT("commercial_ok"));
			C.bDownloaded = true;
			Credits.Add(C);
		}
	}
	UE_LOG(LogStarship, Log, TEXT("Loaded %d sites, %d destinations, %d missions, %d credit lines"), Sites.Num(), Destinations.Num(), Missions.Num(), Credits.Num());
}
