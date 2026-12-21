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

		// Surface of revolution about the vertical axis through (CX, CY): Profile holds (radius, z) pairs in cm, bottom
		// to top. Normals follow the profile's slope, so curved bells shade smoothly.
		void AddLathe(double CX, double CY, const TArray<FVector2D>& Profile, int32 Segs)
		{
			const double Rows = FMath::Max(1, Profile.Num() - 1);
			for (int32 K = 0; K + 1 < Profile.Num(); ++K)
			{
				const double R0 = Profile[K].X, Z0 = Profile[K].Y, R1 = Profile[K + 1].X, Z1 = Profile[K + 1].Y;
				const double Dz = Z1 - Z0, Dr = R0 - R1;
				const double Len = FMath::Max(1e-3, FMath::Sqrt(Dz * Dz + Dr * Dr));
				const double Nr = Dz / Len, Nz = Dr / Len;
				for (int32 I = 0; I < Segs; ++I)
				{
					const double A0 = 2.0 * UE_DOUBLE_PI * I / Segs;
					const double A1 = 2.0 * UE_DOUBLE_PI * (I + 1) / Segs;
					const double C0 = FMath::Cos(A0), S0 = FMath::Sin(A0);
					const double C1 = FMath::Cos(A1), S1 = FMath::Sin(A1);
					AddQuad(FVector(CX + R0 * C0, CY + R0 * S0, Z0), FVector(CX + R0 * C1, CY + R0 * S1, Z0),
						FVector(CX + R1 * C1, CY + R1 * S1, Z1), FVector(CX + R1 * C0, CY + R1 * S0, Z1),
						FVector(Nr * C0, Nr * S0, Nz), FVector(Nr * C1, Nr * S1, Nz),
						FVector(Nr * C1, Nr * S1, Nz), FVector(Nr * C0, Nr * S0, Nz),
						FVector2D(double(I) / Segs, K / Rows), FVector2D(double(I + 1) / Segs, K / Rows),
						FVector2D(double(I + 1) / Segs, (K + 1) / Rows), FVector2D(double(I) / Segs, (K + 1) / Rows));
				}
			}
		}

		// Flat disk facing down at height Z: the aft bulkhead that closes the skirt above the engines.
		void AddDiskDown(double R, double Z, int32 Segs)
		{
			const FVector N(0, 0, -1);
			for (int32 I = 0; I < Segs; ++I)
			{
				const double A0 = 2.0 * UE_DOUBLE_PI * I / Segs;
				const double A1 = 2.0 * UE_DOUBLE_PI * (I + 1) / Segs;
				const FVector C(0, 0, Z);
				const FVector P1(R * FMath::Cos(A1), R * FMath::Sin(A1), Z), P0(R * FMath::Cos(A0), R * FMath::Sin(A0), Z);
				const int32 Base = Verts.Num();
				Verts.Add(C); Verts.Add(P1); Verts.Add(P0);
				Normals.Add(N); Normals.Add(N); Normals.Add(N);
				UVs.Add(FVector2D(0.5, 0.5)); UVs.Add(FVector2D(1, 0)); UVs.Add(FVector2D(0, 1));
				Tris.Add(Base); Tris.Add(Base + 1); Tris.Add(Base + 2);
			}
		}

		void Commit(UProceduralMeshComponent* Mesh, int32 SectionIndex)
		{
			TArray<FLinearColor> Colors;
			TArray<FProcMeshTangent> Tangents;
			Mesh->CreateMeshSection_LinearColor(SectionIndex, Verts, Tris, Normals, UVs, Colors, Tangents, false);
		}
	};

	// One Raptor hanging below the skirt: bell exit at Z = 0, where the plume starts, a parabolic bell up to the
	// throat, the combustion chamber, then the powerhead with two turbopump housings. Bells go into Bells, the rest
	// into Hardware. Sizes in cm; bVac gives the longer vacuum bell with its small throat.
	void AddRaptor(FMeshBuf& Bells, FMeshBuf& Hardware, double CX, double CY, double ExitR, double Length, bool bVac, int32 Segs)
	{
		const double BellLen = Length * (bVac ? 0.74 : 0.62);
		const double ThroatR = ExitR * (bVac ? 0.2 : 0.33);
		TArray<FVector2D> Bell;
		Bell.Add(FVector2D(ExitR + 4.0, -2.0));   // rolled exit lip
		for (int32 K = 0; K <= 10; ++K)
		{
			const double U = K / 10.0;
			Bell.Add(FVector2D(ThroatR + (ExitR - ThroatR) * FMath::Pow(1.0 - U, 1.8), U * BellLen));
		}
		Bells.AddLathe(CX, CY, Bell, Segs);
		const double ChR = ThroatR * 1.55;
		const double PowerZ = BellLen + 62.0;
		const int32 HwSegs = FMath::Max(8, Segs / 2);
		Hardware.AddLathe(CX, CY, { FVector2D(ThroatR, BellLen), FVector2D(ChR, BellLen + 18.0), FVector2D(ChR, BellLen + 55.0),
			FVector2D(ChR * 1.25, PowerZ) }, HwSegs);
		const double Hw = FMath::Max(40.0, Length - PowerZ);
		Hardware.AddLathe(CX, CY, { FVector2D(ChR * 1.25, PowerZ), FVector2D(ChR * 1.2, PowerZ + Hw * 0.45),
			FVector2D(ChR * 0.7, PowerZ + Hw * 0.75), FVector2D(5.0, PowerZ + Hw) }, HwSegs);
		for (const double Side : { -1.0, 1.0 })
		{
			Hardware.AddBox(FVector(CX + Side * ChR * 1.35, CY + Side * ChR * 0.4, PowerZ + Hw * 0.3),
				FVector(ChR * 0.5, ChR * 0.5, Hw * 0.42));
		}
	}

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

	void BuildLatheHull(FMeshBuf& Steel, FMeshBuf& Shield, double TotalH, double R, double OgiveStartZ, bool bHeatShield, double DarkBandZ0, double DarkBandZ1, double ZBase = 0.0)
	{
		constexpr int32 Segs = 48;
		TArray<double> Zs;
		// Cylinder rings every ~2 m, finer rings in the nosecone for a smooth ogive.
		// The skirt starts at ZBase, above the engine bells that hang below it.
		for (int32 I = 0; I <= 24; ++I) { Zs.Add(ZBase + (OgiveStartZ - ZBase) * I / 24.0); }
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

	// The three sea-level Raptors' exits hang about 0.9 m below the aft skirt; the vacuum bells end near the skirt line.
	constexpr double SkirtZ = 90.0;
	FMeshBuf Steel, Tiles, Bells, Hardware;
	BuildLatheHull(Steel, Tiles, H, R, OgiveStart, true, 0.0, 0.0, SkirtZ);
	Hardware.AddDiskDown(R, SkirtZ + 260.0, 48);   // aft bulkhead above the powerheads

	// Two aft flaps (large) and two forward flaps (smaller), dark heat-tile coated.
	for (double Sign : { -1.0, 1.0 })
	{
		Tiles.AddFlap(Sign, R * 0.96, R + 360.0, 180.0, 1500.0, 260.0, 1180.0, 32.0);
		Tiles.AddFlap(Sign, R * 0.80, R + 170.0, H - 1300.0, H - 550.0, H - 1150.0, H - 720.0, 22.0);
		// Upper catch pins / lifting lugs below the forward flaps.
		Steel.AddBox(FVector(0.0, Sign * (R + 45.0), H - 400.0), FVector(38.0, 48.0, 28.0));
	}

	// Six Raptors: 3 sea-level in the middle, 3 vacuum (larger bells) around them, 60 degrees apart.
	for (int32 I = 0; I < 3; ++I)
	{
		const double A = 2.0 * UE_DOUBLE_PI * I / 3.0;
		AddRaptor(Bells, Hardware, 115.0 * FMath::Cos(A), 115.0 * FMath::Sin(A), 65.0, 310.0, false, 24);
		const double Av = A + UE_DOUBLE_PI / 3.0;
		AddRaptor(Bells, Hardware, 275.0 * FMath::Cos(Av), 275.0 * FMath::Sin(Av), 115.0, 460.0, true, 32);
	}

	Steel.Commit(Mesh, 0);
	Tiles.Commit(Mesh, 1);
	Bells.Commit(Mesh, 2);
	Hardware.Commit(Mesh, 3);
	ApplyDefaultMaterials(Mesh);
}

void VehicleMeshBuilder::BuildSuperHeavy(UProceduralMeshComponent* Mesh, double HeightM, double DiameterM)
{
	using namespace VehicleMeshPrivate;
	Mesh->ClearAllMeshSections();
	const double H = HeightM * 100.0;  // 7200 cm
	const double R = DiameterM * 50.0; // 450 cm

	// 33 Raptor exits hang about 1.3 m below the aft skirt, so the bells show from the side as on the real booster.
	constexpr double SkirtZ = 130.0;
	FMeshBuf Steel, Dark, Bells, Hardware;
	// Stainless hull with dark vented hot-stage interstage ring at the top 3 m.
	BuildLatheHull(Steel, Dark, H, R, H, false, H - 300.0, H, SkirtZ);
	Hardware.AddDiskDown(R, SkirtZ + 160.0, 48);   // thrust puck and aft bulkhead above the powerheads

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
			AddRaptor(Bells, Hardware, Rad * FMath::Cos(A), Rad * FMath::Sin(A), 62.0, 310.0, false, 16);
		}
	};
	Ring(3, 95.0, 0.0);
	Ring(10, 235.0, 0.15);
	Ring(20, 385.0, 0.0);

	Steel.Commit(Mesh, 0);
	Dark.Commit(Mesh, 1);
	Bells.Commit(Mesh, 2);
	Hardware.Commit(Mesh, 3);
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
	if (UMaterialInterface* M2 = LoadMat(TEXT("/Game/Materials/M_DarkMetal.M_DarkMetal"))) { Mesh->SetMaterial(2, M2); Mesh->SetMaterial(3, M2); }
	// Raptor bells: heat-tinted bronze steel where the look pass has built it.
	if (UMaterialInterface* Bell = LoadMat(TEXT("/Game/Materials/Look/M_RaptorBell.M_RaptorBell"))) { Mesh->SetMaterial(2, Bell); }
}
