#include "StarshipHUD.h"
#include "SiteData.h"
#include "StarshipGameMode.h"
#include "StarshipPawn.h"
#include "StarshipPlayerController.h"
#include "TelemetryOverlayWidget.h"
#include "Blueprint/UserWidget.h"
#include "Engine/Canvas.h"
#include "Engine/Engine.h"
#include "Engine/Font.h"

namespace StarshipHUDPrivate
{
	const FLinearColor Accent(0.35f, 0.75f, 1.f);
	const FLinearColor Warn(1.f, 0.7f, 0.2f);
	const FLinearColor Bad(1.f, 0.35f, 0.3f);
	const FLinearColor Good(0.4f, 1.f, 0.5f);
	constexpr float LineH = 22.f;
}

void AStarshipHUD::ToggleHudMode()
{
	bUseUmgOverlay = !bUseUmgOverlay;
	if (!bUseUmgOverlay)
	{
		SetUmgVisible(false);
	}
}

void AStarshipHUD::EnsureUmgOverlay()
{
	if (!TelemetryOverlay && PlayerOwner)
	{
		TelemetryOverlay = CreateWidget<UTelemetryOverlayWidget>(PlayerOwner, UTelemetryOverlayWidget::StaticClass());
		if (TelemetryOverlay)
		{
			TelemetryOverlay->AddToViewport(10);
		}
	}
}

void AStarshipHUD::SetUmgVisible(bool bVisible)
{
	if (TelemetryOverlay)
	{
		TelemetryOverlay->SetVisibility(bVisible ? ESlateVisibility::HitTestInvisible : ESlateVisibility::Collapsed);
	}
}

void AStarshipHUD::Line(const FString& Text, float X, float& Y, const FLinearColor& Color, float Scale)
{
	DrawText(Text, Color, X, Y, GEngine ? GEngine->GetMediumFont() : nullptr, Scale);
	Y += StarshipHUDPrivate::LineH * Scale;
}

void AStarshipHUD::DrawHUD()
{
	Super::DrawHUD();
	const AStarshipPlayerController* PC = Cast<AStarshipPlayerController>(PlayerOwner);
	const AStarshipGameMode* Mode = GetWorld()->GetAuthGameMode<AStarshipGameMode>();
	if (PC && PC->bShowCredits) { SetUmgVisible(false); DrawCredits(); return; }
	if (!Mode || Mode->IsMenu()) { SetUmgVisible(false); DrawMenu(); return; }
	if (Mode->IsHudHidden())
	{
		SetUmgVisible(false);
		// Render shots may keep just the mission clock in the corner, as launch broadcasts and Ram's references do.
		const AStarshipPawn* Clocked = PlayerOwner ? Cast<AStarshipPawn>(PlayerOwner->GetPawn()) : nullptr;
		if (Mode->ShowsClock() && Clocked && Clocked->GetSession() && Canvas)
		{
			const int32 T = FMath::Max(0, FMath::FloorToInt(Clocked->GetSession()->GetTime()));
			const FString Clock = FString::Printf(TEXT("T+%02d:%02d:%02d"), T / 3600, (T / 60) % 60, T % 60);
			const float Scale = Canvas->ClipY / 540.f;
			float W = 0.f, H = 0.f;
			UFont* Font = GEngine ? GEngine->GetLargeFont() : nullptr;
			GetTextSize(Clock, W, H, Font, Scale);
			DrawText(Clock, FLinearColor::White, Canvas->ClipX - W - 40.f * Scale, 30.f * Scale, Font, Scale);
		}
		return;
	}

	const AStarshipPawn* Vessel = PlayerOwner ? Cast<AStarshipPawn>(PlayerOwner->GetPawn()) : nullptr;
	const FlightCore::FFlightSession* Session = Vessel ? Vessel->GetSession() : nullptr;
	if (!Session) { SetUmgVisible(false); return; }
	if (Vessel->IsMissionTimelineActive())
	{
		SetUmgVisible(false);
		DrawMissionPanel(Vessel);
		return;
	}

	if (bUseUmgOverlay)
	{
		EnsureUmgOverlay();
		if (TelemetryOverlay)
		{
			SetUmgVisible(true);
			TelemetryOverlay->UpdateFromSession(*Session, Vessel->IsAutopilot(), Mode->GetScenarioLabel(), Mode->GetDisclaimer());
		}
		else
		{
			DrawFlightCanvasFallback();
		}
	}
	else
	{
		SetUmgVisible(false);
		DrawFlightCanvasFallback();
	}
	DrawOutcomeBanner();
}

void AStarshipHUD::DrawMenu()
{
	using namespace StarshipHUDPrivate;
	const AStarshipPlayerController* PC = Cast<AStarshipPlayerController>(PlayerOwner);
	if (!PC) { return; }
	const FSiteDatabase& Db = FSiteDatabase::Get();
	const FFlightSelection& Sel = PC->MenuSelection;
	DrawRect(FLinearColor(0.f, 0.f, 0.f, 0.65f), 40.f, 40.f, 920.f, 520.f);
	float Y = 60.f;
	const float X = 70.f;
	Line(TEXT("STARSHIP LANDING - scenario setup"), X, Y, Accent, 1.4f);
	Y += 10.f;
	const FSiteInfo* Site = Db.FindSite(Sel.SiteId);
	const FPadInfo* Pad = Site ? Site->Pads.FindByPredicate([&Sel](const FPadInfo& P) { return P.Id == Sel.PadId; }) : nullptr;
	const FDestinationInfo* Dest = Db.FindDestination(Sel.Body);
	const bool bEarth = Sel.Body == TEXT("earth");
	auto Row = [&](EMenuRow R, const FString& Label, const FString& Value, bool bActive) {
		const bool bSel = PC->MenuRow == R;
		Line(FString::Printf(TEXT("%s %-12s  < %s >"), bSel ? TEXT(">") : TEXT(" "), *Label, *Value), X, Y,
			!bActive ? FLinearColor(0.5f, 0.5f, 0.5f) : (bSel ? Accent : FLinearColor::White));
	};
	Row(EMenuRow::Vehicle, TEXT("Vehicle"), Sel.Vehicle == TEXT("ship") ? TEXT("Starship (ship, Block 3)") : TEXT("Super Heavy (booster, Block 3)"), true);
	const bool bShipSel = Sel.Vehicle == TEXT("ship");
	const FMissionInfo* MissionInfo = Db.FindMission(Sel.Mission);
	const FlightCore::FMissionSpec* MissionSpec = Sel.GetMissionSpec();
	FString MissionLabel = Sel.Mission == TEXT("full")
		? (bShipSel
			? TEXT("Full Flight (pad launch -> 60 deg belly-flop -> flip -> landing)")
			: TEXT("Full Flight (33-eng liftoff -> hot-stage -> boostback -> 13->5->3 catch)"))
		: TEXT("Terminal Descent");
	if (MissionSpec)
	{
		MissionLabel = FString::Printf(TEXT("%s  [%s]  (you fly: %s)"), UTF8_TO_TCHAR(MissionSpec->Name),
			*FString(UTF8_TO_TCHAR(FlightCore::MissionStatusName(MissionSpec->Status))).ToUpper(),
			Sel.TerminalBody() == TEXT("earth") ? (bShipSel && FlightCore::GetShipVariant(MissionSpec->Variant).bReturnsToEarth ? TEXT("ship return") : TEXT("booster catch"))
			                                     : (Sel.TerminalBody() == TEXT("moon") ? TEXT("Moon landing") : TEXT("Mars landing")));
	}
	Row(EMenuRow::Mission, TEXT("Mission"), MissionLabel, true);
	Row(EMenuRow::Destination, TEXT("Destination"), Dest ? Dest->Name : Sel.Body, MissionSpec == nullptr);
	FString SiteLabel = Site ? Site->Name : TEXT("?");
	if (Site && Site->bFictional) { SiteLabel += TEXT("  [FICTIONAL]"); }
	if (Site && Site->bHypothetical) { SiteLabel += TEXT("  [HYPOTHETICAL]"); }
	if (Site && Site->bPlanned) { SiteLabel += TEXT("  [PLANNED]"); }
	if (Site)
	{
		for (const FGigabayInfo& Bay : Site->Gigabays) { SiteLabel += TEXT("  + ") + Bay.Name; }
	}
	// A mission launches from the chosen site even when its flyable end is on the Moon or Mars.
	Row(EMenuRow::Site, TEXT("Launch site"), SiteLabel, bEarth || MissionSpec != nullptr);
	FString PadLabel = Pad ? Pad->Name : TEXT("-");
	if (Pad && Pad->bHasTower) { PadLabel += Pad->bShipCatch ? TEXT("  (tower: catches booster and ship)") : TEXT("  (tower: catches booster)"); }
	else if (Pad) { PadLabel += TEXT("  (no tower: pad landing)"); }
	if (Pad && Pad->bFuturePad) { PadLabel += TEXT("  [FUTURE PAD]"); }
	Row(EMenuRow::Pad, TEXT("Pad"), PadLabel, bEarth || MissionSpec != nullptr);
	Row(EMenuRow::Fly, TEXT(""), TEXT("FLY  (Enter)"), true);
	Y += 10.f;
	if (bEarth && Pad) { Line(TEXT("Status: ") + Pad->Status, X, Y, FLinearColor(0.8f, 0.8f, 0.8f), 0.85f); }
	if (bEarth && Site && (Site->bFictional || Site->bHypothetical || Site->bPlanned)) { Line(Site->Note.Left(150), X, Y, Warn, 0.85f); }
	if (MissionInfo && !MissionInfo->Fact.IsEmpty()) { Line(MissionInfo->Fact.Left(150), X, Y, FLinearColor(0.8f, 0.8f, 0.8f), 0.85f); }
	if (MissionInfo && Site && MissionInfo->PreferredSites.Num() > 0 && !MissionInfo->PreferredSites.Contains(Site->Id))
	{
		Line(TEXT("Note: this mission is not usually flown from this site."), X, Y, Warn, 0.85f);
	}
	if (!bEarth && Dest) { Line(Dest->Note.Left(150), X, Y, FLinearColor(0.8f, 0.8f, 0.8f), 0.85f); }
	Y += 10.f;
	Line(TEXT("Up/Down choose a row, Left/Right change it, Enter flies, Tab shows credits."), X, Y, FLinearColor(0.7f, 0.7f, 0.7f), 0.85f);
	Line(TEXT("In flight: Space autopilot, W/S throttle, arrows pitch/yaw, Q/E roll, Z/X engines, H UMG/Canvas HUD, C camera, G render preset, R restart, M menu."), X, Y, FLinearColor(0.7f, 0.7f, 0.7f), 0.85f);
	Line(TEXT("Missions play their timeline first (Enter skips), then you fly the landing or catch."), X, Y, FLinearColor(0.7f, 0.7f, 0.7f), 0.85f);
}

void AStarshipHUD::DrawCredits()
{
	using namespace StarshipHUDPrivate;
	const AStarshipPlayerController* PC = Cast<AStarshipPlayerController>(PlayerOwner);
	const TArray<FCreditLine>& Credits = FSiteDatabase::Get().Credits;
	DrawRect(FLinearColor(0.f, 0.f, 0.f, 0.8f), 30.f, 30.f, Canvas->ClipX - 60.f, Canvas->ClipY - 60.f);
	float Y = 45.f;
	const float X = 50.f;
	Line(TEXT("CREDITS AND LICENCES  (Tab closes, Up/Down scroll)"), X, Y, Accent, 1.2f);
	Line(TEXT("[NC] = non-commercial licence: do not monetise any video that shows this item."), X, Y, Warn, 0.85f);
	const int32 First = PC ? FMath::Clamp(PC->CreditScroll, 0, FMath::Max(0, Credits.Num() - 1)) : 0;
	for (int32 I = First; I < Credits.Num() && Y < Canvas->ClipY - 60.f; ++I)
	{
		const FCreditLine& C = Credits[I];
		Line(FString::Printf(TEXT("%s%s"), C.bNonCommercial ? TEXT("[NC] ") : TEXT(""), *C.Title.Left(110)), X, Y, C.bNonCommercial ? Warn : FLinearColor::White, 0.8f);
		Line(FString::Printf(TEXT("      %s | %s | %s"), *C.Credit.Left(90), *C.License.Left(50), *C.Url.Left(90)), X, Y, FLinearColor(0.7f, 0.7f, 0.7f), 0.7f);
	}
}

void AStarshipHUD::DrawFlightCanvasFallback()
{
	using namespace StarshipHUDPrivate;
	const AStarshipGameMode* Mode = GetWorld()->GetAuthGameMode<AStarshipGameMode>();
	const AStarshipPawn* Vessel = PlayerOwner ? Cast<AStarshipPawn>(PlayerOwner->GetPawn()) : nullptr;
	const FlightCore::FFlightSession* Session = Vessel ? Vessel->GetSession() : nullptr;
	if (!Mode || !Session) { return; }

	const FlightCore::FTelemetrySnapshot Snap = FlightCore::BuildTelemetrySnapshot(*Session, Vessel->IsAutopilot());
	const FString Disclaimer = Mode->GetDisclaimer();
	const float PanelH = Disclaimer.IsEmpty() ? 225.f : 250.f;
	DrawRect(FLinearColor(0.02f, 0.04f, 0.07f, 0.75f), 16.f, 14.f, 440.f, PanelH);
	float Y = 22.f;
	const float X = 26.f;
	Line(Mode->GetScenarioLabel() + TEXT("  [CANVAS HUD]"), X, Y, Accent, 1.0f);
	if (!Disclaimer.IsEmpty()) { Line(Disclaimer.Left(120), X, Y, Warn, 0.8f); }

	Line(FString::Printf(TEXT("TIME   %s   PHASE %s"), UTF8_TO_TCHAR(Snap.MissionTimeText.c_str()), UTF8_TO_TCHAR(Snap.PhaseText.c_str())), X, Y);
	Line(FString::Printf(TEXT("SPEED  %s   ALT   %s"), UTF8_TO_TCHAR(Snap.SpeedText.c_str()), UTF8_TO_TCHAR(Snap.AltitudeText.c_str())), X, Y);
	Line(FString::Printf(TEXT("V/S    %s   H/S   %s"), UTF8_TO_TCHAR(Snap.VerticalSpeedText.c_str()), UTF8_TO_TCHAR(Snap.HorizontalSpeedText.c_str())), X, Y);
	Line(FString::Printf(TEXT("PROP   %s"), UTF8_TO_TCHAR(Snap.PropellantText.c_str())), X, Y);
	Line(FString::Printf(TEXT("THR    %s   ENG   %s   MODE %s"),
		UTF8_TO_TCHAR(Snap.ThrottleText.c_str()),
		UTF8_TO_TCHAR(Snap.EngineCountText.c_str()),
		Vessel->IsAutopilot() ? TEXT("AUTO") : TEXT("MANUAL")), X, Y, Vessel->IsAutopilot() ? Accent : Warn);
	if (!Vessel->IsAutopilot())
	{
		Line(FString::Printf(TEXT("manual cmd: throttle %3.0f%%  engines %d"), Vessel->GetCommandedThrottle() * 100.0, Vessel->GetCommandedEngines()), X, Y, Warn, 0.85f);
	}

	// Bottom-center Canvas fallback engine status cluster
	const float ClusterR = FMath::Clamp(Canvas->ClipY * 0.095f, 48.f, 76.f);
	const float Cx = Canvas->ClipX * 0.5f;
	const float Cy = Canvas->ClipY - ClusterR - 36.f;
	DrawRect(FLinearColor(0.02f, 0.04f, 0.07f, 0.72f), Cx - ClusterR - 18.f, Cy - ClusterR - 14.f, (ClusterR + 18.f) * 2.f, (ClusterR + 24.f) * 2.f);
	const std::vector<FlightCore::FEngineSlot>& Layout = FlightCore::GetEngineLayout(Snap.VehicleId);
	for (const FlightCore::FEngineSlot& Slot : Layout)
	{
		const float Ex = Cx + static_cast<float>(Slot.XNorm) * ClusterR;
		const float Ey = Cy - static_cast<float>(Slot.YNorm) * ClusterR;
		const float Sz = FMath::Max(6.f, static_cast<float>(Slot.RadiusNorm) * ClusterR * 1.8f);
		const double B = FlightCore::EngineBrightness(Snap.EngineBitmask, Slot.Index, Snap.Throttle);
		const FLinearColor Col = B > 0.0
			? FLinearColor(0.30f + 0.70f * static_cast<float>(B), 0.75f + 0.25f * static_cast<float>(B), 1.0f, 0.55f + 0.45f * static_cast<float>(B))
			: FLinearColor(0.18f, 0.23f, 0.30f, 0.75f);
		DrawRect(Col, Ex - Sz * 0.5f, Ey - Sz * 0.5f, Sz, Sz);
	}
	float LY = Cy + ClusterR + 8.f;
	Line(FString::Printf(TEXT("ENGINES %s  (H: UMG HUD)"), UTF8_TO_TCHAR(Snap.EngineCountText.c_str())), Cx - 95.f, LY, Accent, 0.85f);
}

void AStarshipHUD::DrawOutcomeBanner()
{
	using namespace StarshipHUDPrivate;
	const AStarshipPawn* Vessel = PlayerOwner ? Cast<AStarshipPawn>(PlayerOwner->GetPawn()) : nullptr;
	const FlightCore::FFlightSession* Session = Vessel ? Vessel->GetSession() : nullptr;
	if (!Session) { return; }

	const FlightCore::EOutcome Outcome = Session->GetOutcome();
	if (Outcome != FlightCore::EOutcome::Flying)
	{
		const FlightCore::FLandingScore& Score = Session->GetScore();
		float RY = Canvas->ClipY * 0.35f;
		const float RX = Canvas->ClipX * 0.5f - 260.f;
		DrawRect(FLinearColor(0.f, 0.f, 0.f, 0.7f), RX - 20.f, RY - 10.f, 560.f, 60.f + 22.f * static_cast<float>(Score.Reasons.size() + 2));
		Line(FString::Printf(TEXT("%s  -  %s  -  score %d / 1000"), UTF8_TO_TCHAR(FlightCore::OutcomeName(Outcome)), Score.bSuccess ? TEXT("SUCCESS") : TEXT("FAILED"), Score.Score),
			RX, RY, Score.bSuccess ? Good : Bad, 1.3f);
		for (const std::string& R : Score.Reasons) { Line(FString(UTF8_TO_TCHAR(R.c_str())), RX, RY, FLinearColor::White, 0.9f); }
		Line(TEXT("R restart   M menu   C camera   H HUD mode"), RX, RY, FLinearColor(0.7f, 0.7f, 0.7f), 0.85f);
	}
}

void AStarshipHUD::DrawMissionPanel(const AStarshipPawn* Vessel)
{
	using namespace StarshipHUDPrivate;
	const FlightCore::FMissionSession* M = Vessel ? Vessel->GetMissionSession() : nullptr;
	const AStarshipGameMode* Mode = GetWorld()->GetAuthGameMode<AStarshipGameMode>();
	if (!M || !Mode) { return; }
	const FlightCore::FMissionPlan& Plan = M->GetPlan();
	const float W = FMath::Min(Canvas->ClipX - 80.f, 1040.f);
	DrawRect(FLinearColor(0.02f, 0.04f, 0.07f, 0.82f), 40.f, 40.f, W, Canvas->ClipY - 80.f);
	float Y = 56.f;
	const float X = 64.f;
	Line(Mode->GetScenarioLabel(), X, Y, Accent, 1.25f);
	if (Plan.Spec)
	{
		Line(FString::Printf(TEXT("%s  |  status: %s  |  %s"), UTF8_TO_TCHAR(FlightCore::MissionTypeName(Plan.Spec->Type)),
			UTF8_TO_TCHAR(FlightCore::MissionStatusName(Plan.Spec->Status)), UTF8_TO_TCHAR(FlightCore::ShipVariantName(Plan.Spec->Variant))),
			X, Y, FLinearColor(0.8f, 0.8f, 0.8f), 0.85f);
		Line(FString(UTF8_TO_TCHAR(Plan.Spec->Note)).Left(140), X, Y, FLinearColor(0.75f, 0.75f, 0.75f), 0.8f);
	}
	const FString Disclaimer = Mode->GetDisclaimer();
	if (!Disclaimer.IsEmpty()) { Line(Disclaimer.Left(140), X, Y, Warn, 0.8f); }
	Y += 6.f;
	Line(FString(UTF8_TO_TCHAR(M->StatusLine().c_str())), X, Y, M->IsAborted() ? Bad : Good, 1.05f);
	// Progress bar for the current phase.
	DrawRect(FLinearColor(0.2f, 0.25f, 0.3f, 0.9f), X, Y + 2.f, W - 60.f, 6.f);
	DrawRect(Accent, X, Y + 2.f, (W - 60.f) * static_cast<float>(M->GetPhaseProgress()), 6.f);
	Y += 16.f;
	for (int32 I = 0; I < static_cast<int32>(Plan.Phases.size()) && Y < Canvas->ClipY - 140.f; ++I)
	{
		const FlightCore::FPhasePlan& P = Plan.Phases[static_cast<size_t>(I)];
		const bool bNow = I == M->GetPhaseIndex();
		const bool bDone = I < M->GetPhaseIndex();
		FString Row = FString::Printf(TEXT("%s %-12s %s"), bDone ? TEXT("v") : (bNow ? TEXT(">") : TEXT(" ")),
			UTF8_TO_TCHAR(FlightCore::FormatMissionClock(P.DurationS).c_str()), UTF8_TO_TCHAR(P.Label.c_str()));
		if (P.DeltaV > 0.0) { Row += FString::Printf(TEXT("   dv %.0f m/s, %.0f t"), P.DeltaV, P.PropellantKg / 1000.0); }
		Line(Row, X, Y, bNow ? Accent : (bDone ? FLinearColor(0.55f, 0.6f, 0.65f) : FLinearColor::White), 0.85f);
	}
	Y += 6.f;
	const FlightCore::FPropellantLedger& L = Plan.Propellant;
	if (L.TankerFlights > 0)
	{
		Line(FString::Printf(TEXT("Tankers %d x %.0f t delivered  |  boil-off %.0f t  |  transfer losses %.0f t  |  ship after refill %.0f t"),
			L.TankerFlights, L.PerTankerDeliveredKg / 1000.0, L.BoilOffKg / 1000.0, L.TransferLossKg / 1000.0, L.ShipAfterTransferKg / 1000.0),
			X, Y, FLinearColor(0.8f, 0.85f, 0.9f), 0.8f);
	}
	if (M->GetUnitsDone() > 0) { Line(FString::Printf(TEXT("Done so far: %d"), M->GetUnitsDone()), X, Y, Good, 0.85f); }
	Line(M->IsAborted() ? TEXT("This mission cannot fly as planned.  M menu") : TEXT("Enter skips to the part you fly.  M menu"), X, Y, FLinearColor(0.7f, 0.7f, 0.7f), 0.8f);
}
