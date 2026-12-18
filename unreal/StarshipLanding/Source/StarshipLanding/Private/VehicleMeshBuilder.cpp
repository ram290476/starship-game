#include "VehicleMeshBuilder.h"
#include "ProceduralMeshComponent.h"
#include "Materials/MaterialInterface.h"

namespace VehicleMeshPrivate
{
	struct FMeshBuf
	{
		TArray<FVector> Verts;
		TArray<int32> Tris;
		TArray<FVector> Normals;
		TArray<FVector2D> UVs;

		void AddQuad(const FVector& A, const FVector& B, const FVector& C, const FVector& D,
			const FVector& NA, const FVector& NB, const FVector& NC, const FVector& ND,
			const FVector2D& UA, const FVector2D& UB, const FVector2D& UC, const FVector2D& UD)
		{
			const int32 Base = Verts.Num();
			Verts.Add(A); Verts.Add(B); Verts.Add(C); Verts.Add(D);
			Normals.Add(NA); Normals.Add(NB); Normals.Add(NC); Normals.Add(ND);
			UVs.Add(UA); UVs.Add(UB); UVs.Add(UC); UVs.Add(UD);
			Tris.Add(Base + 0); Tris.Add(Base + 1); Tris.Add(Base + 2);
			Tris.Add(Base + 0); Tris.Add(Base + 2); Tris.Add(Base + 3);
		}

		void AddBox(const FVector& Center, const FVector& HalfExtents)
		{
			const double X0 = Center.X - HalfExtents.X, X1 = Center.X + HalfExtents.X;
			const double Y0 = Center.Y - HalfExtents.Y, Y1 = Center.Y + HalfExtents.Y;
			const double Z0 = Center.Z - HalfExtents.Z, Z1 = Center.Z + HalfExtents.Z;
			auto Face = [&](const FVector& A, const FVector& B, const FVector& C, const FVector& D, const FVector& N)
			{
				AddQuad(A, B, C, D, N, N, N, N, FVector2D(0, 0), FVector2D(1, 0), FVector2D(1, 1), FVector2D(0, 1));
			};
			Face(FVector(X1, Y0, Z0), FVector(X1, Y1, Z0), FVector(X1, Y1, Z1), FVector(X1, Y0, Z1), FVector(1, 0, 0));
			Face(FVector(X0, Y1, Z0), FVector(X0, Y0, Z0), FVector(X0, Y0, Z1), FVector(X0, Y1, Z1), FVector(-1, 0, 0));
			Face(FVector(X0, Y1, Z0), FVector(X1, Y1, Z0), FVector(X1, Y1, Z1), FVector(X0, Y1, Z1), FVector(0, 1, 0));
			Face(FVector(X1, Y0, Z0), FVector(X0, Y0, Z0), FVector(X0, Y0, Z1), FVector(X1, Y0, Z1), FVector(0, -1, 0));
			Face(FVector(X0, Y0, Z1), FVector(X1, Y0, Z1), FVector(X1, Y1, Z1), FVector(X0, Y1, Z1), FVector(0, 0, 1));
			Face(FVector(X0, Y1, Z0), FVector(X1, Y1, Z0), FVector(X1, Y0, Z0), FVector(X0, Y0, Z0), FVector(0, 0, -1));
		}

		// Extruded prism for flaps (root chord at Y0, tip chord at Y1; windward +X, leeward -X).
		void AddFlap(double YSign, double RootY, double TipY, double ZBotRoot, double ZTopRoot, double ZBotTip, double ZTopTip, double HalfThick)
		{
			const double YR = YSign * RootY, YT = YSign * TipY;
			const FVector R0(+HalfThick, YR, ZBotRoot), R1(+HalfThick, YR, ZTopRoot);
			const FVector T0(+HalfThick, YT, ZBotTip),  T1(+HalfThick, YT, ZTopTip);
			const FVector L0(-HalfThick, YR, ZBotRoot), L1(-HalfThick, YR, ZTopRoot);
			const FVector K0(-HalfThick, YT, ZBotTip),  K1(-HalfThick, YT, ZTopTip);
			auto Face = [&](const FVector& A, const FVector& B, const FVector& C, const FVector& D)
			{
				const FVector N = FVector::CrossProduct(B - A, C - A).GetSafeNormal();
				AddQuad(A, B, C, D, N, N, N, N, FVector2D(0, 0), FVector2D(1, 0), FVector2D(1, 1), FVector2D(0, 1));
			};
			if (YSign > 0)
			{
				Face(R0, T0, T1, R1); // +X face
				Face(K0, L0, L1, K1); // -X face
				Face(L1, R1, T1, K1); // top edge
				Face(R0, L0, K0, T0); // bottom edge
				Face(T0, K0, K1, T1); // tip edge
			}
			else
			{
				Face(T0, R0, R1, T1);
				Face(L0, K0, K1, L1);
				Face(R1, L1, K1, T1);
				Face(L0, R0, T0, K0);
				Face(K0, T0, T1, K1);
			}
		}

		// Simple conical Raptor engine bell (exit at ZBot, throat at ZTop).
		void AddNozzle(double CX, double CY, double ZBot, double ZTop, double RBot, double RTop, int32 Segs = 12)
		{
			for (int32 I = 0; I < Segs; ++I)
			{
				const double A0 = 2.0 * UE_DOUBLE_PI * I / Segs;
				const double A1 = 2.0 * UE_DOUBLE_PI * (I + 1) / Segs;
				const double C0 = FMath::Cos(A0), S0 = FMath::Sin(A0);
				const double C1 = FMath::Cos(A1), S1 = FMath::Sin(A1);
				const FVector P0(CX + RBot * C0, CY + RBot * S0, ZBot);
				const FVector P1(CX + RBot * C1, CY + RBot * S1, ZBot);
				const FVector P2(CX + RTop * C1, CY + RTop * S1, ZTop);
				const FVector P3(CX + RTop * C0, CY + RTop * S0, ZTop);
				const FVector N0(C0, S0, 0.2), N1(C1, S1, 0.2);
				AddQuad(P0, P1, P2, P3, N0.GetSafeNormal(), N1.GetSafeNormal(), N1.GetSafeNormal(), N0.GetSafeNormal(),
					FVector2D(0, 0), FVector2D(1, 0), FVector2D(1, 1), FVector2D(0, 1));
			}
		}

		void Commit(UProceduralMeshComponent* Mesh, int32 SectionIndex)
		{
			TArray<FLinearColor> Colors;
			TArray<FProcMeshTangent> Tangents;
			Mesh->CreateMeshSection_LinearColor(SectionIndex, Verts, Tris, Normals, UVs, Colors, Tangents, false);
		}
	};

	// Tangent-ogive profile radius at height Z (cm) for Starship (cylinder up to OgiveStartZ, ogive above).
	double StarshipRadius(double Z, double R, double TotalH, double OgiveStartZ)
	{
		if (Z <= OgiveStartZ) { return R; }
		const double L = FMath::Max(1.0, TotalH - OgiveStartZ);
		const double X = FMath::Clamp(Z - OgiveStartZ, 0.0, L);
		// Tangent ogive: Rho = (R^2 + L^2) / (2R)
		const double Rho = (R * R + L * L) / (2.0 * R);
		const double Rad = FMath::Sqrt(FMath::Max(0.0, Rho * Rho - X * X)) + R - Rho;
		return FMath::Max(6.0, Rad); // rounded 6 cm nose tip cap
	}

	void BuildLatheHull(FMeshBuf& Steel, FMeshBuf& Shield, double TotalH, double R, double OgiveStartZ, bool bHeatShield, double DarkBandZ0, double DarkBandZ1)
	{
		constexpr int32 Segs = 48;
		TArray<double> Zs;
		// Cylinder rings every ~2 m, finer rings in the nosecone for a smooth ogive.
		for (int32 I = 0; I <= 24; ++I) { Zs.Add(OgiveStartZ * I / 24.0); }
		if (TotalH > OgiveStartZ + 1.0)
		{
			for (int32 I = 1; I <= 20; ++I) { Zs.Add(OgiveStartZ + (TotalH - OgiveStartZ) * I / 20.0); }
		}

		for (int32 RIdx = 0; RIdx + 1 < Zs.Num(); ++RIdx)
		{
			const double Z0 = Zs[RIdx], Z1 = Zs[RIdx + 1];
			const double R0 = StarshipRadius(Z0, R, TotalH, OgiveStartZ);
			const double R1 = StarshipRadius(Z1, R, TotalH, OgiveStartZ);
			const double Dz = Z1 - Z0, Dr = R0 - R1;
			const double SlopeLen = FMath::Sqrt(Dz * Dz + Dr * Dr);
			const double Nr = SlopeLen > 1e-3 ? Dz / SlopeLen : 1.0;
			const double Nz = SlopeLen > 1e-3 ? Dr / SlopeLen : 0.0;
			const bool bInDarkBand = (DarkBandZ1 > DarkBandZ0) && ((Z0 + Z1) * 0.5 >= DarkBandZ0) && ((Z0 + Z1) * 0.5 <= DarkBandZ1);

			for (int32 S = 0; S < Segs; ++S)
			{
				const double A0 = 2.0 * UE_DOUBLE_PI * S / Segs;
				const double A1 = 2.0 * UE_DOUBLE_PI * (S + 1) / Segs;
				const double AMid = 0.5 * (A0 + A1);
				const bool bTile = bInDarkBand || (bHeatShield && FMath::Cos(AMid) > 0.0);
				FMeshBuf& Target = bTile ? Shield : Steel;

				const double C0 = FMath::Cos(A0), S0 = FMath::Sin(A0);
				const double C1 = FMath::Cos(A1), S1 = FMath::Sin(A1);
				const FVector P0(R0 * C0, R0 * S0, Z0);
				const FVector P1(R0 * C1, R0 * S1, Z0);
				const FVector P2(R1 * C1, R1 * S1, Z1);
				const FVector P3(R1 * C0, R1 * S0, Z1);
				const FVector N0(Nr * C0, Nr * S0, Nz);
				const FVector N1(Nr * C1, Nr * S1, Nz);
				Target.AddQuad(P0, P1, P2, P3, N0, N1, N1, N0,
					FVector2D(static_cast<double>(S) / Segs, Z0 / TotalH),
					FVector2D(static_cast<double>(S + 1) / Segs, Z0 / TotalH),
					FVector2D(static_cast<double>(S + 1) / Segs, Z1 / TotalH),
					FVector2D(static_cast<double>(S) / Segs, Z1 / TotalH));
			}
		}
	}
}

void VehicleMeshBuilder::BuildStarship(UProceduralMeshComponent* Mesh, double HeightM, double DiameterM)
{
	using namespace VehicleMeshPrivate;
	Mesh->ClearAllMeshSections();
	const double H = HeightM * 100.0;   // 5200 cm
	const double R = DiameterM * 50.0;  // 450 cm
	const double OgiveStart = H * 0.68; // ~35.4 m cylindrical barrel + ~16.6 m ogive nose

	FMeshBuf Steel, Tiles, Bells;
	BuildLatheHull(Steel, Tiles, H, R, OgiveStart, true, 0.0, 0.0);

	// Two aft flaps (large) and two forward flaps (smaller), dark heat-tile coated.
	for (double Sign : { -1.0, 1.0 })
	{
		Tiles.AddFlap(Sign, R * 0.96, R + 360.0, 180.0, 1500.0, 260.0, 1180.0, 32.0);
		Tiles.AddFlap(Sign, R * 0.80, R + 170.0, H - 1300.0, H - 550.0, H - 1150.0, H - 720.0, 22.0);
		// Upper catch pins / lifting lugs below the forward flaps.
		Steel.AddBox(FVector(0.0, Sign * (R + 45.0), H - 400.0), FVector(38.0, 48.0, 28.0));
	}

	// Aft engine bay bulkhead + 6 Raptor nozzles (3 inner SL + 3 outer larger Vac).
	for (int32 I = 0; I < 3; ++I)
	{
		const double A = 2.0 * UE_DOUBLE_PI * I / 3.0;
		Bells.AddNozzle(115.0 * FMath::Cos(A), 115.0 * FMath::Sin(A), 0.0, 220.0, 65.0, 28.0);
		const double Av = A + UE_DOUBLE_PI / 3.0;
		Bells.AddNozzle(275.0 * FMath::Cos(Av), 275.0 * FMath::Sin(Av), 0.0, 280.0, 115.0, 34.0);
	}

	Steel.Commit(Mesh, 0);
	Tiles.Commit(Mesh, 1);
	Bells.Commit(Mesh, 2);
	ApplyDefaultMaterials(Mesh);
}

void VehicleMeshBuilder::BuildSuperHeavy(UProceduralMeshComponent* Mesh, double HeightM, double DiameterM)
{
	using namespace VehicleMeshPrivate;
	Mesh->ClearAllMeshSections();
	const double H = HeightM * 100.0;  // 7200 cm
	const double R = DiameterM * 50.0; // 450 cm

	FMeshBuf Steel, Dark, Bells;
	// Stainless hull with dark vented hot-stage interstage ring at the top 3 m.
	BuildLatheHull(Steel, Dark, H, R, H, false, H - 300.0, H);

	// 4 waffle grid fins near the top + 2 catch pins on the sides + aerodynamic chines.
	for (int32 I = 0; I < 4; ++I)
	{
		const double A = UE_DOUBLE_PI * 0.25 + UE_DOUBLE_PI * 0.5 * I;
		const double CX = (R + 185.0) * FMath::Cos(A);
		const double CY = (R + 185.0) * FMath::Sin(A);
		Dark.AddBox(FVector(CX, CY, H - 480.0), FVector(165.0, 165.0, 22.0));
	}
	for (double Sign : { -1.0, 1.0 })
	{
		Steel.AddBox(FVector(0.0, Sign * (R + 55.0), H - 400.0), FVector(45.0, 60.0, 32.0));
		// Chine / COPV fairing along the lower half.
		Steel.AddBox(FVector(Sign * (R + 22.0), 0.0, H * 0.28), FVector(28.0, 55.0, H * 0.25));
	}

	// 33 Raptor 3 nozzles: 3 center + 10 middle + 20 outer ring.
	auto Ring = [&](int32 Count, double Rad, double Phase)
	{
		for (int32 I = 0; I < Count; ++I)
		{
			const double A = Phase + 2.0 * UE_DOUBLE_PI * I / Count;
			Bells.AddNozzle(Rad * FMath::Cos(A), Rad * FMath::Sin(A), 0.0, 210.0, 62.0, 26.0, 10);
		}
	};
	Ring(3, 95.0, 0.0);
	Ring(10, 235.0, 0.15);
	Ring(20, 385.0, 0.0);

	Steel.Commit(Mesh, 0);
	Dark.Commit(Mesh, 1);
	Bells.Commit(Mesh, 2);
	ApplyDefaultMaterials(Mesh);
}

void VehicleMeshBuilder::ApplyDefaultMaterials(UProceduralMeshComponent* Mesh)
{
	auto LoadMat = [](const TCHAR* Path) -> UMaterialInterface*
	{
		return LoadObject<UMaterialInterface>(nullptr, Path);
	};
	if (UMaterialInterface* M0 = LoadMat(TEXT("/Game/Materials/M_StainlessSteel.M_StainlessSteel"))) { Mesh->SetMaterial(0, M0); }
	if (UMaterialInterface* M1 = LoadMat(TEXT("/Game/Materials/M_HeatShield.M_HeatShield"))) { Mesh->SetMaterial(1, M1); }
	if (UMaterialInterface* M2 = LoadMat(TEXT("/Game/Materials/M_DarkMetal.M_DarkMetal"))) { Mesh->SetMaterial(2, M2); }
}
