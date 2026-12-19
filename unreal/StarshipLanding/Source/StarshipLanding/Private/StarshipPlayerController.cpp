#include "StarshipPlayerController.h"
#include "SiteData.h"
#include "StarshipCinematicCamera.h"
#include "StarshipHUD.h"
#include "StarshipPawn.h"
#include "EnhancedInputComponent.h"
#include "EnhancedInputSubsystems.h"
#include "EnhancedPlayerInput.h"
#include "InputAction.h"
#include "InputMappingContext.h"
#include "InputModifiers.h"
#include "Engine/LocalPlayer.h"
#include "Scalability.h"

UInputAction* AStarshipPlayerController::MakeAction(const TCHAR* Name, bool bAxis)
{
	UInputAction* A = NewObject<UInputAction>(this, Name);
	A->ValueType = bAxis ? EInputActionValueType::Axis1D : EInputActionValueType::Boolean;
	Actions.Add(A);
	return A;
}

void AStarshipPlayerController::MapAxis(UInputAction* Action, FKey Positive, FKey Negative)
{
	Context->MapKey(Action, Positive);
	FEnhancedActionKeyMapping& Neg = Context->MapKey(Action, Negative);
	Neg.Modifiers.Add(NewObject<UInputModifierNegate>(Context));
}

void AStarshipPlayerController::SetupInputComponent()
{
	Super::SetupInputComponent();
	Context = NewObject<UInputMappingContext>(this, TEXT("IMC_Starship"));

	// Flight axes (polled every tick).
	ThrottleAxis = MakeAction(TEXT("IA_Throttle"), true);
	PitchAxis = MakeAction(TEXT("IA_Pitch"), true);
	YawAxis = MakeAction(TEXT("IA_Yaw"), true);
	RollAxis = MakeAction(TEXT("IA_Roll"), true);
	MapAxis(ThrottleAxis, EKeys::W, EKeys::S);
	MapAxis(PitchAxis, EKeys::Up, EKeys::Down);
	MapAxis(YawAxis, EKeys::Right, EKeys::Left);
	MapAxis(RollAxis, EKeys::E, EKeys::Q);

	UEnhancedInputComponent* Input = CastChecked<UEnhancedInputComponent>(InputComponent);
	struct FButton { const TCHAR* Name; FKey Key; FKey Alt; void (AStarshipPlayerController::*Fn)(); };
	const FButton Buttons[] = {
		{ TEXT("IA_NavUp"), EKeys::Up, EKeys::W, &AStarshipPlayerController::OnNavUp },
		{ TEXT("IA_NavDown"), EKeys::Down, EKeys::S, &AStarshipPlayerController::OnNavDown },
		{ TEXT("IA_NavLeft"), EKeys::Left, EKeys::A, &AStarshipPlayerController::OnNavLeft },
		{ TEXT("IA_NavRight"), EKeys::Right, EKeys::D, &AStarshipPlayerController::OnNavRight },
		{ TEXT("IA_Confirm"), EKeys::Enter, EKeys::SpaceBar, &AStarshipPlayerController::OnConfirm },
		{ TEXT("IA_Credits"), EKeys::Tab, EKeys::F1, &AStarshipPlayerController::OnCredits },
		{ TEXT("IA_Autopilot"), EKeys::SpaceBar, EKeys::P, &AStarshipPlayerController::OnAutopilot },
		{ TEXT("IA_Camera"), EKeys::C, EKeys::V, &AStarshipPlayerController::OnCamera },
		{ TEXT("IA_Restart"), EKeys::R, EKeys::F5, &AStarshipPlayerController::OnRestart },
		{ TEXT("IA_Menu"), EKeys::M, EKeys::BackSpace, &AStarshipPlayerController::OnMenu },
		{ TEXT("IA_EnginesUp"), EKeys::X, EKeys::Add, &AStarshipPlayerController::OnEnginesUp },
		{ TEXT("IA_EnginesDown"), EKeys::Z, EKeys::Subtract, &AStarshipPlayerController::OnEnginesDown },
		{ TEXT("IA_HudMode"), EKeys::H, EKeys::F2, &AStarshipPlayerController::OnToggleHudMode },
		{ TEXT("IA_RenderQuality"), EKeys::G, EKeys::F3, &AStarshipPlayerController::OnToggleRenderQuality },
	};
	for (const FButton& B : Buttons)
	{
		UInputAction* A = MakeAction(B.Name, false);
		Context->MapKey(A, B.Key);
		Context->MapKey(A, B.Alt);
		Input->BindAction(A, ETriggerEvent::Started, this, B.Fn);
	}
}

void AStarshipPlayerController::BeginPlay()
{
	Super::BeginPlay();
	if (UEnhancedInputLocalPlayerSubsystem* Sub = ULocalPlayer::GetSubsystem<UEnhancedInputLocalPlayerSubsystem>(GetLocalPlayer()))
	{
		Sub->AddMappingContext(Context, 0);
	}
	if (const AStarshipGameMode* Mode = GetStarshipMode())
	{
		MenuSelection = Mode->GetSelection();
		// ?Quality=cine (render shots): start in the Cinematic preset.
		if (Mode->WantsCinematicQuality() && !bCinematicQuality) { OnToggleRenderQuality(); }
	}
	SetInputMode(FInputModeGameOnly());
}

AStarshipGameMode* AStarshipPlayerController::GetStarshipMode() const
{
	return GetWorld() ? GetWorld()->GetAuthGameMode<AStarshipGameMode>() : nullptr;
}

bool AStarshipPlayerController::InMenu() const
{
	const AStarshipGameMode* Mode = GetStarshipMode();
	return !Mode || Mode->IsMenu();
}

void AStarshipPlayerController::PlayerTick(float DeltaTime)
{
	Super::PlayerTick(DeltaTime);
	AStarshipPawn* Vessel = Cast<AStarshipPawn>(GetPawn());
	if (!Vessel) { return; }
	const UEnhancedInputLocalPlayerSubsystem* Sub = ULocalPlayer::GetSubsystem<UEnhancedInputLocalPlayerSubsystem>(GetLocalPlayer());
	const UEnhancedPlayerInput* Keys = Sub ? Sub->GetPlayerInput() : nullptr;
	if (!Keys) { return; }
	Vessel->SetManualAxes(Keys->GetActionValue(ThrottleAxis).Get<float>(), Keys->GetActionValue(PitchAxis).Get<float>(),
		Keys->GetActionValue(YawAxis).Get<float>(), Keys->GetActionValue(RollAxis).Get<float>());
}

void AStarshipPlayerController::OnNav(int32 DRow, int32 DValue)
{
	if (bShowCredits) { CreditScroll = FMath::Max(0, CreditScroll + DRow * 3); return; }
	if (!InMenu()) { return; }
	const int32 Rows = static_cast<int32>(EMenuRow::Count);
	MenuRow = static_cast<EMenuRow>((static_cast<int32>(MenuRow) + DRow + Rows) % Rows);
	if (DValue == 0) { return; }

	const FSiteDatabase& Db = FSiteDatabase::Get();
	auto Cycle = [DValue](const TArray<FString>& Options, const FString& Current) {
		const int32 I = FMath::Max(0, Options.IndexOfByKey(Current));
		return Options[(I + DValue + Options.Num()) % Options.Num()];
	};
	switch (MenuRow)
	{
	case EMenuRow::Vehicle:
		MenuSelection.Vehicle = Cycle({ TEXT("booster"), TEXT("ship") }, MenuSelection.Vehicle);
		if (MenuSelection.GetMissionSpec()) { MenuSelection.Body = MenuSelection.TerminalBody(); }
		break;
	case EMenuRow::Mission:
	{
		// Terminal descent, full flight, then every mission in Missions.json (Starlink ... crewed Mars landing).
		TArray<FString> Missions = { TEXT("descent"), TEXT("full") };
		for (const FMissionInfo& M : Db.Missions) { Missions.Add(M.Id); }
		MenuSelection.Mission = Cycle(Missions, MenuSelection.Mission);
		if (MenuSelection.GetMissionSpec()) { MenuSelection.Body = MenuSelection.TerminalBody(); }
		break;
	}
	case EMenuRow::Destination:
		// A catalogue mission sets its own destination.
		if (!MenuSelection.GetMissionSpec())
		{
			MenuSelection.Body = Cycle({ TEXT("earth"), TEXT("moon"), TEXT("mars") }, MenuSelection.Body);
		}
		break;
	case EMenuRow::Site:
	{
		TArray<FString> Ids;
		for (const FSiteInfo& S : Db.Sites) { Ids.Add(S.Id); }
		if (Ids.Num() == 0) { break; }
		MenuSelection.SiteId = Cycle(Ids, MenuSelection.SiteId);
		const FSiteInfo* Site = Db.FindSite(MenuSelection.SiteId);
		MenuSelection.PadId = Site && Site->Pads.Num() > 0 ? Site->Pads[0].Id : FString();
		break;
	}
	case EMenuRow::Pad:
	{
		const FSiteInfo* Site = Db.FindSite(MenuSelection.SiteId);
		TArray<FString> Ids;
		if (Site) { for (const FPadInfo& P : Site->Pads) { Ids.Add(P.Id); } }
		if (Ids.Num() > 0) { MenuSelection.PadId = Cycle(Ids, MenuSelection.PadId); }
		break;
	}
	default: break;
	}
}

void AStarshipPlayerController::OnConfirm()
{
	if (!InMenu())
	{
		// In a mission, Enter skips the rest of the timeline to the flyable end.
		if (AStarshipPawn* Vessel = Cast<AStarshipPawn>(GetPawn()))
		{
			if (Vessel->IsMissionTimelineActive()) { Vessel->SkipMission(); }
		}
		return;
	}
	if (bShowCredits) { return; }
	if (MenuRow != EMenuRow::Fly) { MenuRow = EMenuRow::Fly; return; }
	if (AStarshipGameMode* Mode = GetStarshipMode()) { Mode->Fly(MenuSelection); }
}

void AStarshipPlayerController::OnCredits()
{
	bShowCredits = !bShowCredits;
	CreditScroll = 0;
}

void AStarshipPlayerController::OnAutopilot()
{
	if (AStarshipPawn* Vessel = Cast<AStarshipPawn>(GetPawn())) { Vessel->ToggleAutopilot(); }
}

void AStarshipPlayerController::OnCamera()
{
	AStarshipPawn* Vessel = Cast<AStarshipPawn>(GetPawn());
	const AStarshipGameMode* Mode = GetStarshipMode();
	if (!Vessel || !Mode || !Mode->GetCinematicCamera()) { return; }
	bCinematic = !bCinematic;
	SetViewTargetWithBlend(bCinematic ? static_cast<AActor*>(Mode->GetCinematicCamera()) : static_cast<AActor*>(Vessel), 0.6f);
}

void AStarshipPlayerController::OnRestart()
{
	if (AStarshipPawn* Vessel = Cast<AStarshipPawn>(GetPawn())) { Vessel->RestartFlight(); }
}

void AStarshipPlayerController::OnMenu()
{
	if (InMenu()) { return; }
	if (AStarshipGameMode* Mode = GetStarshipMode()) { Mode->ReturnToMenu(); }
}

void AStarshipPlayerController::OnEnginesUp()
{
	if (AStarshipPawn* Vessel = Cast<AStarshipPawn>(GetPawn())) { Vessel->AdjustEngines(1); }
}

void AStarshipPlayerController::OnEnginesDown()
{
	if (AStarshipPawn* Vessel = Cast<AStarshipPawn>(GetPawn())) { Vessel->AdjustEngines(-1); }
}

void AStarshipPlayerController::OnToggleHudMode()
{
	if (AStarshipHUD* StarshipHud = Cast<AStarshipHUD>(GetHUD()))
	{
		StarshipHud->ToggleHudMode();
	}
}

void AStarshipPlayerController::OnToggleRenderQuality()
{
	// Two presets (see unreal/README.md, "Cinematic look"):
	//  * Cinematic: Epic scalability, high-quality motion blur and depth of field, for recording with Movie Render Queue
	//    or flying on a strong GPU. Expect roughly half the frame rate of Performance.
	//  * Performance: High scalability (the project default), for a playable frame rate on the Mac mini.
	bCinematicQuality = !bCinematicQuality;
	Scalability::FQualityLevels Levels = Scalability::GetQualityLevels();
	Levels.SetFromSingleQualityLevel(bCinematicQuality ? 3 : 2);
	Scalability::SetQualityLevels(Levels);
	if (bCinematicQuality)
	{
		ConsoleCommand(TEXT("r.MotionBlurQuality 4"));
		ConsoleCommand(TEXT("r.DepthOfFieldQuality 4"));
		ConsoleCommand(TEXT("r.VolumetricFog.GridPixelSize 8"));
	}
	else
	{
		ConsoleCommand(TEXT("r.MotionBlurQuality 3"));
		ConsoleCommand(TEXT("r.DepthOfFieldQuality 2"));
		ConsoleCommand(TEXT("r.VolumetricFog.GridPixelSize 16"));
	}
}
