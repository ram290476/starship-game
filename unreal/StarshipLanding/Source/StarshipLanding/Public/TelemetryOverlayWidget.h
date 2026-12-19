// Launch-broadcast-style UMG telemetry overlay built purely in C++ (no binary .uasset required).
// Original vector shapes and engine fonts; zero SpaceX logos or wordmarks.
// Reads live telemetry and per-engine bitmask from FlightCore::BuildTelemetrySnapshot.
#pragma once

#include "CoreMinimal.h"
#include "Blueprint/UserWidget.h"
#include "FlightCore/FlightCore.h"
#include "TelemetryOverlayWidget.generated.h"

class UBorder;
class UProgressBar;
class UTextBlock;

UCLASS()
class STARSHIPLANDING_API UTelemetryOverlayWidget : public UUserWidget
{
	GENERATED_BODY()

public:
	void UpdateFromSession(const FlightCore::FFlightSession& Session, bool bAutopilot,
		const FString& ScenarioLabel, const FString& Disclaimer);

	const FlightCore::FTelemetrySnapshot& GetLastSnapshot() const { return LastSnapshot; }

protected:
	virtual TSharedRef<SWidget> RebuildWidget() override;
	virtual int32 NativePaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry,
		const FSlateRect& MyCullingRect, FSlateWindowElementList& OutDrawElements,
		int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;

private:
	void BuildLayout();
	UTextBlock* MakeLabel(const FString& InitialText, int32 FontSize, const FLinearColor& Color, bool bBold = false);

	FlightCore::FTelemetrySnapshot LastSnapshot;
	bool bHasSnapshot = false;

	UPROPERTY() TObjectPtr<UTextBlock> ScenarioText;
	UPROPERTY() TObjectPtr<UBorder> DisclaimerBanner;
	UPROPERTY() TObjectPtr<UTextBlock> DisclaimerText;
	UPROPERTY() TObjectPtr<UTextBlock> MissionTimeValue;
	UPROPERTY() TObjectPtr<UTextBlock> SpeedValue;
	UPROPERTY() TObjectPtr<UTextBlock> AltitudeValue;
	UPROPERTY() TObjectPtr<UTextBlock> VerticalSpeedValue;
	UPROPERTY() TObjectPtr<UTextBlock> HorizontalSpeedValue;
	UPROPERTY() TObjectPtr<UTextBlock> PropellantValue;
	UPROPERTY() TObjectPtr<UProgressBar> PropellantBar;
	UPROPERTY() TObjectPtr<UTextBlock> ThrottleValue;
	UPROPERTY() TObjectPtr<UProgressBar> ThrottleBar;
	UPROPERTY() TObjectPtr<UTextBlock> PhaseValue;
	UPROPERTY() TObjectPtr<UTextBlock> EngineHeaderText;
	UPROPERTY() TObjectPtr<UTextBlock> EngineCountText;
};
