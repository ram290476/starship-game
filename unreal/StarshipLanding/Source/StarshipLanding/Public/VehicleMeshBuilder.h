// Procedural Block 3 Starship (52 m x 9 m) and Super Heavy (72 m x 9 m) meshes built with
// UProceduralMeshComponent when the Sketchfab CC BY 4.0 models have not been imported yet.
// Sections: 0 = brushed stainless steel, 1 = matte black heat-shield tiles / dark hardware, 2 = Raptor bells.
#pragma once

#include "CoreMinimal.h"

class UProceduralMeshComponent;

namespace VehicleMeshBuilder
{
	// Base at Z = 0, nose at Z = Height * 100 cm. Windward heat shield faces +X.
	void BuildStarship(UProceduralMeshComponent* Mesh, double HeightM, double DiameterM);
	void BuildSuperHeavy(UProceduralMeshComponent* Mesh, double HeightM, double DiameterM);
	void ApplyDefaultMaterials(UProceduralMeshComponent* Mesh);
}
