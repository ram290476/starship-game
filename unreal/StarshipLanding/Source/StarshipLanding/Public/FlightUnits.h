// FlightCore uses SI metres with X east, Y up, Z south (right-handed, like the web build).
// Unreal uses centimetres with X east, Y south, Z up (left-handed). These helpers do the swap.
#pragma once

#include "CoreMinimal.h"
#include "FlightCore/FlightCore.h"

namespace FlightUnits
{
	inline FVector ToUnrealCm(const FlightCore::FVec3& V) { return FVector(V.X, V.Z, V.Y) * 100.0; }
	inline FVector ToUnrealDir(const FlightCore::FVec3& V) { return FVector(V.X, V.Z, V.Y); }

	// Orientation from the body's nose (+Y body) and +X body axes, so the handedness flip stays exact.
	inline FQuat ToUnrealQuat(const FlightCore::FQuat4& Q)
	{
		const FVector Up = ToUnrealDir(FlightCore::RotateVec(Q, { 0, 1, 0 }));
		const FVector Fwd = ToUnrealDir(FlightCore::RotateVec(Q, { 1, 0, 0 }));
		return FRotationMatrix::MakeFromZX(Up, Fwd).ToQuat();
	}
}
