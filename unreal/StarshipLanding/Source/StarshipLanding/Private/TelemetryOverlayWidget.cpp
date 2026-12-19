#include "TelemetryOverlayWidget.h"
#include "Blueprint/WidgetTree.h"
#include "Components/Border.h"
#include "Components/CanvasPanel.h"
#include "Components/CanvasPanelSlot.h"
#include "Components/HorizontalBox.h"
#include "Components/HorizontalBoxSlot.h"
#include "Components/ProgressBar.h"
#include "Components/TextBlock.h"
#include "Components/VerticalBox.h"
#include "Components/VerticalBoxSlot.h"
#include "Rendering/DrawElements.h"
#include "Styling/CoreStyle.h"

namespace TelemetryOverlayPrivate
{
	const FLinearColor PanelBg(0.03f, 0.05f, 0.08f, 0.80f);
	const FLinearColor BannerBg(0.28f, 0.16f, 0.02f, 0.88f);
	const FLinearColor AccentCyan(0.32f, 0.84f, 1.0f, 1.0f);
	const FLinearColor MutedLabel(0.66f, 0.74f, 0.82f, 1.0f);
	const FLinearColor ValueWhite(0.95f, 0.97f, 1.0f, 1.0f);
	const FLinearColor WarnAmber(1.0f, 0.76f, 0.24f, 1.0f);
	const FLinearColor EngineOffColor(0.18f, 0.23f, 0.30f, 0.75f);
	const FLinearColor SkirtRingColor(0.30f, 0.40f, 0.52f, 0.65f);

	void DrawCircle(FSlateWindowElementList& OutDrawElements, int32 LayerId, const FGeometry& Geo,
		const FVector2D& Center, float Radius, int32 Segments, const FLinearColor& Color, float Thickness)
	{
		TArray<FVector2D> Pts;
		Pts.Reserve(Segments + 1);
		for (int32 I = 0; I <= Segments; ++I)
		{
			const float Ang = (2.0f * PI * static_cast<float>(I)) / static_cast<float>(Segments);
			Pts.Add(Center + FVector2D(FMath::Cos(Ang) * Radius, -FMath::Sin(Ang) * Radius));
		}
		FSlateDrawElement::MakeLines(OutDrawElements, LayerId, Geo.ToPaintGeometry(), Pts, ESlateDrawEffect::None, Color, true, Thickness);
	}
}

TSharedRef<SWidget> UTelemetryOverlayWidget::RebuildWidget()
{
	if (WidgetTree && !WidgetTree->RootWidget)
	{
		BuildLayout();
	}
	return Super::RebuildWidget();
}

UTextBlock* UTelemetryOverlayWidget::MakeLabel(const FString& InitialText, int32 FontSize, const FLinearColor& Color, bool bBold)
{
	UTextBlock* Block = WidgetTree->ConstructWidget<UTextBlock>(UTextBlock::StaticClass());
	Block->SetText(FText::FromString(InitialText));
	Block->SetColorAndOpacity(FSlateColor(Color));
	FSlateFontInfo Font = FCoreStyle::GetDefaultFontStyle(bBold ? "Bold" : "Regular", FontSize);
	Block->SetFont(Font);
	return Block;
}

void UTelemetryOverlayWidget::BuildLayout()
{
	using namespace TelemetryOverlayPrivate;

	UCanvasPanel* Root = WidgetTree->ConstructWidget<UCanvasPanel>(UCanvasPanel::StaticClass(), TEXT("TelemetryRoot"));
	WidgetTree->RootWidget = Root;

	// Top-left telemetry panel (fits cleanly at both 16:9 and 16:10)
	UBorder* Panel = WidgetTree->ConstructWidget<UBorder>(UBorder::StaticClass(), TEXT("TopLeftPanel"));
	Panel->SetBrushColor(PanelBg);
	Panel->SetPadding(FMargin(14.f, 12.f, 14.f, 12.f));
	if (UCanvasPanelSlot* PanelSlot = Root->AddChildToCanvas(Panel))
	{
		PanelSlot->SetAnchors(FAnchors(0.f, 0.f, 0.f, 0.f));
		PanelSlot->SetPosition(FVector2D(20.f, 18.f));
		PanelSlot->SetAutoSize(true);
	}

	UVerticalBox* VBox = WidgetTree->ConstructWidget<UVerticalBox>(UVerticalBox::StaticClass(), TEXT("TelemetryRows"));
	Panel->SetContent(VBox);

	VBox->AddChildToVerticalBox(MakeLabel(TEXT("VEHICLE TELEMETRY"), 11, AccentCyan, true));
	ScenarioText = MakeLabel(TEXT("STARSHIP SIM"), 12, ValueWhite, true);
	VBox->AddChildToVerticalBox(ScenarioText);

	DisclaimerBanner = WidgetTree->ConstructWidget<UBorder>(UBorder::StaticClass(), TEXT("DisclaimerBanner"));
	DisclaimerBanner->SetBrushColor(BannerBg);
	DisclaimerBanner->SetPadding(FMargin(8.f, 4.f, 8.f, 4.f));
	DisclaimerBanner->SetVisibility(ESlateVisibility::Collapsed);
	DisclaimerText = MakeLabel(TEXT(""), 9, WarnAmber, true);
	DisclaimerBanner->SetContent(DisclaimerText);
	if (UVerticalBoxSlot* BSlot = VBox->AddChildToVerticalBox(DisclaimerBanner))
	{
		BSlot->SetPadding(FMargin(0.f, 6.f, 0.f, 4.f));
	}

	auto AddMetricRow = [&](const FString& Caption, UTextBlock*& OutValue)
	{
		UHorizontalBox* Row = WidgetTree->ConstructWidget<UHorizontalBox>(UHorizontalBox::StaticClass());
		UTextBlock* Cap = MakeLabel(Caption, 10, MutedLabel, false);
		OutValue = MakeLabel(TEXT("--"), 11, ValueWhite, true);
		if (UHorizontalBoxSlot* S1 = Row->AddChildToHorizontalBox(Cap))
		{
			S1->SetSize(FSlateChildSize(ESlateSizeRule::Fill));
			S1->SetPadding(FMargin(0.f, 2.f, 16.f, 2.f));
		}
		if (UHorizontalBoxSlot* S2 = Row->AddChildToHorizontalBox(OutValue))
		{
			S2->SetPadding(FMargin(0.f, 2.f, 0.f, 2.f));
		}
		VBox->AddChildToVerticalBox(Row);
	};

	AddMetricRow(TEXT("MISSION TIME"), MissionTimeValue);
	AddMetricRow(TEXT("SPEED"), SpeedValue);
	AddMetricRow(TEXT("ALTITUDE"), AltitudeValue);
	AddMetricRow(TEXT("VERT SPEED"), VerticalSpeedValue);
	AddMetricRow(TEXT("HORIZ SPEED"), HorizontalSpeedValue);
	AddMetricRow(TEXT("PROPELLANT"), PropellantValue);

	PropellantBar = WidgetTree->ConstructWidget<UProgressBar>(UProgressBar::StaticClass(), TEXT("PropellantBar"));
	PropellantBar->SetFillColorAndOpacity(AccentCyan);
	PropellantBar->SetPercent(0.f);
	if (UVerticalBoxSlot* PSlot = VBox->AddChildToVerticalBox(PropellantBar))
	{
		PSlot->SetPadding(FMargin(0.f, 2.f, 0.f, 6.f));
	}

	AddMetricRow(TEXT("THROTTLE"), ThrottleValue);
	ThrottleBar = WidgetTree->ConstructWidget<UProgressBar>(UProgressBar::StaticClass(), TEXT("ThrottleBar"));
	ThrottleBar->SetFillColorAndOpacity(WarnAmber);
	ThrottleBar->SetPercent(0.f);
	if (UVerticalBoxSlot* TSlot = VBox->AddChildToVerticalBox(ThrottleBar))
	{
		TSlot->SetPadding(FMargin(0.f, 2.f, 0.f, 6.f));
	}

	AddMetricRow(TEXT("PHASE"), PhaseValue);

	// Bottom-center engine status caption bar (ring icons painted in NativePaint above this footer)
	UBorder* EngineFooter = WidgetTree->ConstructWidget<UBorder>(UBorder::StaticClass(), TEXT("EngineFooter"));
	EngineFooter->SetBrushColor(PanelBg);
	EngineFooter->SetPadding(FMargin(14.f, 6.f, 14.f, 6.f));
	if (UCanvasPanelSlot* FSlot = Root->AddChildToCanvas(EngineFooter))
	{
		FSlot->SetAnchors(FAnchors(0.5f, 1.f, 0.5f, 1.f));
		FSlot->SetAlignment(FVector2D(0.5f, 1.f));
		FSlot->SetPosition(FVector2D(0.f, -14.f));
		FSlot->SetAutoSize(true);
	}
	UHorizontalBox* FooterRow = WidgetTree->ConstructWidget<UHorizontalBox>(UHorizontalBox::StaticClass());
	EngineHeaderText = MakeLabel(TEXT("ENGINES"), 10, AccentCyan, true);
	EngineCountText = MakeLabel(TEXT("0 / 33"), 10, ValueWhite, true);
	if (UHorizontalBoxSlot* E1 = FooterRow->AddChildToHorizontalBox(EngineHeaderText)) { E1->SetPadding(FMargin(0.f, 0.f, 12.f, 0.f)); }
	FooterRow->AddChildToHorizontalBox(EngineCountText);
	EngineFooter->SetContent(FooterRow);
}

void UTelemetryOverlayWidget::UpdateFromSession(const FlightCore::FFlightSession& Session, bool bAutopilot,
	const FString& ScenarioLabel, const FString& Disclaimer)
{
	LastSnapshot = FlightCore::BuildTelemetrySnapshot(Session, bAutopilot);
	bHasSnapshot = true;

	if (ScenarioText) { ScenarioText->SetText(FText::FromString(ScenarioLabel)); }
	if (DisclaimerBanner && DisclaimerText)
	{
		if (Disclaimer.IsEmpty())
		{
			DisclaimerBanner->SetVisibility(ESlateVisibility::Collapsed);
		}
		else
		{
			DisclaimerBanner->SetVisibility(ESlateVisibility::Visible);
			DisclaimerText->SetText(FText::FromString(Disclaimer.Left(120)));
		}
	}
	if (MissionTimeValue) { MissionTimeValue->SetText(FText::FromString(UTF8_TO_TCHAR(LastSnapshot.MissionTimeText.c_str()))); }
	if (SpeedValue) { SpeedValue->SetText(FText::FromString(UTF8_TO_TCHAR(LastSnapshot.SpeedText.c_str()))); }
	if (AltitudeValue) { AltitudeValue->SetText(FText::FromString(UTF8_TO_TCHAR(LastSnapshot.AltitudeText.c_str()))); }
	if (VerticalSpeedValue) { VerticalSpeedValue->SetText(FText::FromString(UTF8_TO_TCHAR(LastSnapshot.VerticalSpeedText.c_str()))); }
	if (HorizontalSpeedValue) { HorizontalSpeedValue->SetText(FText::FromString(UTF8_TO_TCHAR(LastSnapshot.HorizontalSpeedText.c_str()))); }
	if (PropellantValue) { PropellantValue->SetText(FText::FromString(UTF8_TO_TCHAR(LastSnapshot.PropellantText.c_str()))); }
	if (PropellantBar) { PropellantBar->SetPercent(static_cast<float>(LastSnapshot.PropellantPct / 100.0)); }
	if (ThrottleValue) { ThrottleValue->SetText(FText::FromString(UTF8_TO_TCHAR(LastSnapshot.ThrottleText.c_str()))); }
	if (ThrottleBar) { ThrottleBar->SetPercent(static_cast<float>(LastSnapshot.Throttle)); }
	if (PhaseValue)
	{
		const FString ModeTag = bAutopilot ? TEXT("AUTO") : TEXT("MAN");
		PhaseValue->SetText(FText::FromString(FString::Printf(TEXT("%s (%s)"), UTF8_TO_TCHAR(LastSnapshot.PhaseText.c_str()), *ModeTag)));
	}
	if (EngineHeaderText)
	{
		EngineHeaderText->SetText(FText::FromString(
			LastSnapshot.VehicleId == FlightCore::EVehicle::Booster
				? TEXT("SUPER HEAVY  3C / 10M / 20O")
				: TEXT("STARSHIP  3 SL / 3 VAC")));
	}
	if (EngineCountText) { EngineCountText->SetText(FText::FromString(UTF8_TO_TCHAR(LastSnapshot.EngineCountText.c_str()))); }
}

int32 UTelemetryOverlayWidget::NativePaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry,
	const FSlateRect& MyCullingRect, FSlateWindowElementList& OutDrawElements,
	int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	int32 MaxLayer = Super::NativePaint(Args, AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle, bParentEnabled);
	if (!bHasSnapshot) { return MaxLayer; }

	using namespace TelemetryOverlayPrivate;
	const FVector2D Size = AllottedGeometry.GetLocalSize();
	const float ClusterRadius = FMath::Clamp(Size.Y * 0.105f, 54.f, 88.f);
	const FVector2D ClusterCenter(Size.X * 0.5f, Size.Y - ClusterRadius - 56.f);

	// Outer engine skirt ring
	DrawCircle(OutDrawElements, MaxLayer + 1, AllottedGeometry, ClusterCenter, ClusterRadius + 6.f, 48, SkirtRingColor, 1.5f);

	const std::vector<FlightCore::FEngineSlot>& Layout = FlightCore::GetEngineLayout(LastSnapshot.VehicleId);
	for (const FlightCore::FEngineSlot& Slot : Layout)
	{
		const FVector2D Pos = ClusterCenter + FVector2D(
			static_cast<float>(Slot.XNorm) * ClusterRadius,
			-static_cast<float>(Slot.YNorm) * ClusterRadius);
		const float NozzleR = FMath::Max(3.5f, static_cast<float>(Slot.RadiusNorm) * ClusterRadius);
		const double Brightness = FlightCore::EngineBrightness(LastSnapshot.EngineBitmask, Slot.Index, LastSnapshot.Throttle);
		const bool bLit = Brightness > 0.0;
		const float B = static_cast<float>(Brightness);
		const FLinearColor RingColor = bLit
			? FLinearColor(0.30f + 0.70f * B, 0.75f + 0.25f * B, 1.0f, 0.55f + 0.45f * B)
			: EngineOffColor;

		DrawCircle(OutDrawElements, MaxLayer + 2, AllottedGeometry, Pos, NozzleR, 18, RingColor, bLit ? 2.4f : 1.2f);
		if (bLit)
		{
			DrawCircle(OutDrawElements, MaxLayer + 3, AllottedGeometry, Pos, NozzleR * 0.48f, 14,
				FLinearColor(0.85f * B + 0.15f, 0.94f * B + 0.06f, 1.0f, B), 2.2f);
		}
	}
	return MaxLayer + 3;
}
