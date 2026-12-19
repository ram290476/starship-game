// Input (Enhanced Input, built in code so no input assets are needed), the setup menu state,
// and the chase/cinematic camera switch.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/PlayerController.h"
#include "StarshipGameMode.h"
#include "StarshipPlayerController.generated.h"

class UInputAction;
class UInputMappingContext;
struct FInputActionValue;

UENUM()
enum class EMenuRow : uint8 { Vehicle, Mission, Destination, Site, Pad, Fly, Count };

UCLASS()
class STARSHIPLANDING_API AStarshipPlayerController : public APlayerController
{
	GENERATED_BODY()

public:
	virtual void SetupInputComponent() override;
	virtual void BeginPlay() override;
	virtual void PlayerTick(float DeltaTime) override;

	// Menu state read by the HUD.
	FFlightSelection MenuSelection;
	EMenuRow MenuRow = EMenuRow::Vehicle;
	bool bShowCredits = false;
	int32 CreditScroll = 0;
	bool bCinematic = false;
	// G / F3: Cinematic (Epic) or Performance (High) render preset.
	bool bCinematicQuality = false;

private:
	UInputAction* MakeAction(const TCHAR* Name, bool bAxis);
	void MapAxis(UInputAction* Action, FKey Positive, FKey Negative);

	void OnNav(int32 DRow, int32 DValue);
	void OnNavUp() { OnNav(-1, 0); }
	void OnNavDown() { OnNav(1, 0); }
	void OnNavLeft() { OnNav(0, -1); }
	void OnNavRight() { OnNav(0, 1); }
	void OnConfirm();
	void OnCredits();
	void OnAutopilot();
	void OnCamera();
	void OnRestart();
	void OnMenu();
	void OnEnginesUp();
	void OnEnginesDown();
	void OnToggleHudMode();
	void OnToggleRenderQuality();

	AStarshipGameMode* GetStarshipMode() const;
	bool InMenu() const;

	UPROPERTY() TObjectPtr<UInputMappingContext> Context;
	UPROPERTY() TArray<TObjectPtr<UInputAction>> Actions;
	UPROPERTY() TObjectPtr<UInputAction> ThrottleAxis;
	UPROPERTY() TObjectPtr<UInputAction> PitchAxis;
	UPROPERTY() TObjectPtr<UInputAction> YawAxis;
	UPROPERTY() TObjectPtr<UInputAction> RollAxis;
};
