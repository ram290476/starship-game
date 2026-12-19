// HUD controller: UMG launch-broadcast telemetry overlay (default) with Canvas HUD fallback toggle,
// plus setup menu, credits (from the media manifest), and landing result summary.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/HUD.h"
#include "StarshipHUD.generated.h"

class UTelemetryOverlayWidget;

UCLASS()
class STARSHIPLANDING_API AStarshipHUD : public AHUD
{
	GENERATED_BODY()
public:
	virtual void DrawHUD() override;

	void ToggleHudMode();
	bool IsUsingUmgOverlay() const { return bUseUmgOverlay; }

private:
	void EnsureUmgOverlay();
	void SetUmgVisible(bool bVisible);
	void DrawMenu();
	void DrawCredits();
	void DrawFlightCanvasFallback();
	void DrawOutcomeBanner();
	void Line(const FString& Text, float X, float& Y, const FLinearColor& Color = FLinearColor::White, float Scale = 1.f);

	bool bUseUmgOverlay = true;
	UPROPERTY() TObjectPtr<UTelemetryOverlayWidget> TelemetryOverlay;
};
