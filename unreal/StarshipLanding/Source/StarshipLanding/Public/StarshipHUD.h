// Canvas HUD: setup menu, credits (from the media manifest), flight telemetry and the landing result.
// Canvas keeps the project free of binary UMG assets; swap for UMG later if wanted.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/HUD.h"
#include "StarshipHUD.generated.h"

UCLASS()
class STARSHIPLANDING_API AStarshipHUD : public AHUD
{
	GENERATED_BODY()
public:
	virtual void DrawHUD() override;
private:
	void DrawMenu();
	void DrawCredits();
	void DrawFlight();
	void Line(const FString& Text, float X, float& Y, const FLinearColor& Color = FLinearColor::White, float Scale = 1.f);
};
