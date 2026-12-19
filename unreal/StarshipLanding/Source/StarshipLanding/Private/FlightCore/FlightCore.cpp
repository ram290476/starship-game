// FlightCore implementation. See FlightCore.h. No Unreal headers on purpose.
#include "FlightCore/FlightCore.h"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdio>

namespace FlightCore
{
	static double Tf(double TonnesForce) { return TonnesForce * 1000.0 * G0; }

	// ---------------------------------------------------------------- Bodies
	// Mean surface gravity, NASA planetary fact sheets:
	//   Earth 9.820  https://nssdc.gsfc.nasa.gov/planetary/factsheet/earthfact.html
	//   Moon  1.62   https://nssdc.gsfc.nasa.gov/planetary/factsheet/moonfact.html
	//   Mars  3.73   https://nssdc.gsfc.nasa.gov/planetary/factsheet/marsfact.html
	// Earth: surface density 1.217 kg/m^3, scale height 8.5 km (Earth fact sheet).
	// Mars: surface density ~0.016 kg/m^3, scale height 11.0 km (Mars fact sheet).
	// Moon: collisionless exosphere, no drag at landing speeds.
	// Flat ground and constant g over the descent: game assumption.
	static const FBodyConstants GBodies[3] = {
		{ EBody::Earth, "Earth", 9.82, 1.217, 8500.0, true },
		{ EBody::Moon, "Moon", 1.62, 0.0, 1.0, false },
		{ EBody::Mars, "Mars", 3.73, 0.016, 11000.0, true },
	};

	// --------------------------------------------------------------- Engines
	// Raptor 3: 250 tf sea level, 275 tf vacuum. https://en.wikipedia.org/wiki/SpaceX_Raptor
	// Isp 330 s sea level / 350 s vacuum (Block 3 Super Heavy). https://en.wikipedia.org/wiki/SpaceX_Super_Heavy
	// (The Starship infobox lists 327 s at sea level; no Raptor 3-specific Isp is published.)
	static const FEngineConstants GRaptorSL = { "Raptor 3", Tf(250.0), Tf(275.0), 330.0, 350.0 };
	// Raptor Vacuum Isp 380 s: https://en.wikipedia.org/wiki/SpaceX_Starship
	// game assumption: RVac thrust (no RVac-specific figure in the grounding pack; SpaceX's ship total of
	// 1,614 tf over 6 engines is ~269 tf each, https://www.spacex.com/vehicles/starship/). SL thrust unused.
	static const FEngineConstants GRaptorVac = { "Raptor Vacuum", Tf(200.0), Tf(275.0), 330.0, 380.0 };

	// -------------------------------------------------------------- Vehicles
	// Block 3 dimensions, propellant and engine counts: https://www.spacex.com/vehicles/starship/
	//   Ship 52 m x 9 m, 1,600 t propellant, 6 Raptors (3 sea-level + 3 vacuum).
	//   Booster 72 m x 9 m, 3,650 t propellant, 33 Raptors, 13 maneuverable center engines.
	// Dry masses are game assumptions: no official Block 3 figures exist.
	//   Ship 100 t: Musk 2021 "roughly 100 t" (early ship), https://en.wikipedia.org/wiki/SpaceX_Starship
	//   Booster 275 t: Wikipedia infobox, listed under Block 2, https://en.wikipedia.org/wiki/SpaceX_Super_Heavy
	// Min throttle 40%, gimbal 15 deg (gimbal range per Wikipedia), RCS torque, Cd: game assumptions.
	static const FVehicleConstants GVehicles[2] = {
		{ EVehicle::Ship, "Starship", 52.0, 9.0, 100000.0, 1600000.0, 6, 3, GRaptorSL, 0.4, 15.0 * Pi / 180.0, 22000000.0, 0.5, 1.28 },
		{ EVehicle::Booster, "Super Heavy", 72.0, 9.0, 275000.0, 3650000.0, 33, 13, GRaptorSL, 0.4, 15.0 * Pi / 180.0, 45000000.0, 0.5, 1.15 },
	};

	const FBodyConstants& GetBody(EBody Body) { return GBodies[static_cast<int>(Body)]; }
	const FVehicleConstants& GetVehicle(EVehicle Vehicle) { return GVehicles[static_cast<int>(Vehicle)]; }
	const FEngineConstants& RaptorSeaLevel() { return GRaptorSL; }
	const FEngineConstants& RaptorVacuum() { return GRaptorVac; }

	// game assumption: SpaceX publishes no catch or landing tolerances (grounding/GROUNDING.md section 3c).
	FLandingTolerances PadTolerances() { return { 2.5, 2.0, 5.0, 15.0, 0.0, 1.5 }; }
	FLandingTolerances CatchTolerances() { return { 1.2, 1.0, 3.0, 5.0, 0.0, 3.5 }; }

	double CatchBaseAltitude(const FVehicleConstants& V) { return ChopstickAltitudeM - (V.Height - PinBelowNoseM); }

	// ------------------------------------------------------------------ Math
	double Clamp(double V, double Lo, double Hi) { return std::max(Lo, std::min(Hi, V)); }
	FVec3 Add(const FVec3& A, const FVec3& B) { return { A.X + B.X, A.Y + B.Y, A.Z + B.Z }; }
	FVec3 Sub(const FVec3& A, const FVec3& B) { return { A.X - B.X, A.Y - B.Y, A.Z - B.Z }; }
	FVec3 Scale(const FVec3& A, double S) { return { A.X * S, A.Y * S, A.Z * S }; }
	double Dot(const FVec3& A, const FVec3& B) { return A.X * B.X + A.Y * B.Y + A.Z * B.Z; }
	FVec3 Cross(const FVec3& A, const FVec3& B) { return { A.Y * B.Z - A.Z * B.Y, A.Z * B.X - A.X * B.Z, A.X * B.Y - A.Y * B.X }; }
	double Length(const FVec3& A) { return std::sqrt(A.X * A.X + A.Y * A.Y + A.Z * A.Z); }
	FVec3 Normalize(const FVec3& A)
	{
		const double L = Length(A);
		if (L < 1e-12) { return { 0, 1, 0 }; }
		return Scale(A, 1.0 / L);
	}
	FQuat4 MulQuat(const FQuat4& A, const FQuat4& B)
	{
		return {
			A.W * B.W - A.X * B.X - A.Y * B.Y - A.Z * B.Z,
			A.W * B.X + A.X * B.W + A.Y * B.Z - A.Z * B.Y,
			A.W * B.Y - A.X * B.Z + A.Y * B.W + A.Z * B.X,
			A.W * B.Z + A.X * B.Y - A.Y * B.X + A.Z * B.W };
	}
	FQuat4 NormalizeQuat(const FQuat4& Q)
	{
		const double L = std::sqrt(Q.W * Q.W + Q.X * Q.X + Q.Y * Q.Y + Q.Z * Q.Z);
		if (L < 1e-12) { return { 1, 0, 0, 0 }; }
		return { Q.W / L, Q.X / L, Q.Y / L, Q.Z / L };
	}
	FQuat4 QuatAxisAngle(const FVec3& Axis, double Angle)
	{
		const FVec3 N = Normalize(Axis);
		const double S = std::sin(Angle * 0.5);
		return { std::cos(Angle * 0.5), N.X * S, N.Y * S, N.Z * S };
	}
	FVec3 RotateVec(const FQuat4& Q, const FVec3& V)
	{
		const double Tx = 2 * (Q.Y * V.Z - Q.Z * V.Y);
		const double Ty = 2 * (Q.Z * V.X - Q.X * V.Z);
		const double Tz = 2 * (Q.X * V.Y - Q.Y * V.X);
		return { V.X + Q.W * Tx + (Q.Y * Tz - Q.Z * Ty), V.Y + Q.W * Ty + (Q.Z * Tx - Q.X * Tz), V.Z + Q.W * Tz + (Q.X * Ty - Q.Y * Tx) };
	}
	FVec3 InverseRotateVec(const FQuat4& Q, const FVec3& V) { return RotateVec({ Q.W, -Q.X, -Q.Y, -Q.Z }, V); }
	FQuat4 IntegrateQuat(const FQuat4& Q, const FVec3& W, double Dt)
	{
		const double Mag = Length(W);
		const double Angle = Mag * Dt;
		FQuat4 Dq;
		if (Angle < 1e-8) { Dq = { 1, W.X * Dt * 0.5, W.Y * Dt * 0.5, W.Z * Dt * 0.5 }; }
		else
		{
			const double S = std::sin(Angle * 0.5) / Mag;
			Dq = { std::cos(Angle * 0.5), W.X * S, W.Y * S, W.Z * S };
		}
		return NormalizeQuat(MulQuat(Q, Dq));
	}

	// ----------------------------------------------------- Kinematics, aero
	FKinematics ComputeKinematics(const FState& S, double Length)
	{
		FKinematics K;
		K.Nose = RotateVec(S.Q, { 0, 1, 0 });
		const double Half = Length / 2;
		const FVec3 OmegaW = RotateVec(S.Q, S.W);
		const FVec3 R = Scale(K.Nose, -Half);
		const FVec3 Spin = Cross(OmegaW, R);
		K.Base = Add(S.P, R);
		K.BaseVel = Add(S.V, Spin);
		K.TiltRad = std::acos(Clamp(K.Nose.Y, -1, 1));
		return K;
	}

	double AtmosphericDensity(const FBodyConstants& Body, double AltitudeM)
	{
		if (!Body.bAtmosphere || Body.Rho0 <= 0 || Body.ScaleHeight <= 0) { return 0; }
		return Body.Rho0 * std::exp(-std::max(0.0, AltitudeM) / Body.ScaleHeight);
	}

	// Quadratic drag; area and Cd blend axial/broadside by angle of attack. No aero moment (flaps not modelled).
	FVec3 AerodynamicDrag(const FBodyConstants& Body, double Altitude, const FVec3& Velocity, const FVec3& Nose, const FVehicleConstants& V)
	{
		const double Speed = Length(Velocity);
		if (Speed < 1e-6) { return {}; }
		const double Rho = AtmosphericDensity(Body, Altitude);
		if (Rho <= 0) { return {}; }
		const FVec3 VHat = Scale(Velocity, 1.0 / Speed);
		const double CosA = Clamp(Dot(Nose, VHat), -1, 1);
		const double Axial = std::fabs(CosA);
		const double Broad = std::sqrt(std::max(0.0, 1 - CosA * CosA));
		const double R = V.Diameter / 2;
		const double Area = Pi * R * R * Axial + V.Diameter * V.Height * Broad;
		const double Cd = V.CdAxial * Axial + V.CdBroadside * Broad;
		return Scale(VHat, -0.5 * Cd * Rho * Area * Speed * Speed);
	}

	double MassFlowRate(double ThrustN, double IspS)
	{
		if (ThrustN <= 0 || IspS <= 0) { return 0; }
		return ThrustN / (IspS * G0);
	}

	// game assumption: thrust and Isp blend linearly in density between the published SL and vacuum endpoints.
	void EnginePerformance(const FEngineConstants& E, const FBodyConstants& Body, double AltitudeM, double& OutThrust, double& OutIsp)
	{
		const double Rho = AtmosphericDensity(Body, AltitudeM);
		const double VacFrac = (Body.bAtmosphere && Body.Rho0 > 0) ? Clamp(1 - Rho / Body.Rho0, 0, 1) : 1.0;
		OutThrust = E.ThrustSL + (E.ThrustVac - E.ThrustSL) * VacFrac;
		OutIsp = E.IspSL + (E.IspVac - E.IspSL) * VacFrac;
	}

	FVec3 ThrustBodyDirection(double GimbalX, double GimbalZ)
	{
		const double Cx = std::cos(GimbalX), Sx = std::sin(GimbalX), Cz = std::cos(GimbalZ), Sz = std::sin(GimbalZ);
		return { -Cx * Sz, Cx * Cz, Sx };
	}

	FVec3 GimbalMoment(double Height, double Thrust, double GimbalX, double GimbalZ)
	{
		return Cross({ 0, -Height / 2, 0 }, Scale(ThrustBodyDirection(GimbalX, GimbalZ), Thrust));
	}

	// game assumption: uniform-cylinder inertia.
	double PitchInertia(const FVehicleConstants& V, double Mass)
	{
		const double R = V.Diameter / 2;
		return Mass * (R * R / 4 + V.Height * V.Height / 12);
	}
	double RollInertia(const FVehicleConstants& V, double Mass)
	{
		const double R = V.Diameter / 2;
		return Mass * (R * R / 2);
	}

	// ------------------------------------------------------------ Integrator
	FState StepVehicle(const FState& S, const FControl& C, const FBodyConstants& Body, const FVehicleConstants& V, double Dt, FStepInfo* OutInfo)
	{
		const double Mass = V.DryMass + std::max(0.0, S.Propellant);
		const FVec3 Nose = RotateVec(S.Q, { 0, 1, 0 });
		const double Altitude = S.P.Y;

		const int MaxAllowedEngines = C.bAllowFullCluster ? V.EngineCount : V.MaxLandingEngines;
		int Engines = std::max(0, std::min(MaxAllowedEngines, C.Engines));
		double Throttle = Clamp(C.Throttle, 0, 1);
		if (Throttle < V.MinThrottle) { Throttle = 0; Engines = 0; }

		double Thrust = 0.0;
		double WantMassFlow = 0.0;
		if (V.Id == EVehicle::Ship && Engines > V.MaxLandingEngines)
		{
			// Ship full-cluster ascent: 3 center sea-level Raptors + (Engines - 3) outer Raptor Vacuum engines.
			const int SlCount = V.MaxLandingEngines;
			const int VacCount = Engines - SlCount;
			double SlThrust = 0.0, SlIsp = 0.0;
			double VacThrust = 0.0, VacIsp = 0.0;
			EnginePerformance(GRaptorSL, Body, std::max(0.0, Altitude), SlThrust, SlIsp);
			EnginePerformance(GRaptorVac, Body, std::max(0.0, Altitude), VacThrust, VacIsp);
			const double SlTotal = SlCount * Throttle * SlThrust;
			const double VacTotal = VacCount * Throttle * VacThrust;
			Thrust = SlTotal + VacTotal;
			WantMassFlow = MassFlowRate(SlTotal, SlIsp) + MassFlowRate(VacTotal, VacIsp);
		}
		else
		{
			double PerfThrust = 0.0, PerfIsp = 0.0;
			EnginePerformance(V.Engine, Body, std::max(0.0, Altitude), PerfThrust, PerfIsp);
			Thrust = Engines * Throttle * PerfThrust;
			WantMassFlow = MassFlowRate(Thrust, PerfIsp);
		}

		double Propellant = std::max(0.0, S.Propellant);
		if (Thrust > 0 && Dt > 0)
		{
			if (Propellant <= 0) { Thrust = 0; }
			else
			{
				const double Want = WantMassFlow * Dt;
				if (Want <= Propellant) { Propellant -= Want; }
				else
				{
					const double Frac = Want > 0.0 ? (Propellant / Want) : 0.0;
					Thrust *= Frac;
					Propellant = 0;
				}
			}
		}

		const double Gx = Clamp(C.GimbalX, -V.MaxGimbal, V.MaxGimbal);
		const double Gz = Clamp(C.GimbalZ, -V.MaxGimbal, V.MaxGimbal);
		const FVec3 ForceB = Scale(ThrustBodyDirection(Gx, Gz), Thrust);
		const FVec3 ForceW = RotateVec(S.Q, ForceB);
		const FVec3 DragW = AerodynamicDrag(Body, Altitude, S.V, Nose, V);
		const FVec3 Gravity = { 0, -Mass * Body.G, 0 };
		const FVec3 Accel = Scale(Add(Add(ForceW, DragW), Gravity), 1.0 / Mass);

		const FVec3 GimbalTorque = Cross({ 0, -V.Height / 2, 0 }, ForceB);
		const FVec3 Rcs = { Clamp(C.RcsX, -V.RcsTorque, V.RcsTorque), Clamp(C.RcsY, -V.RcsTorque, V.RcsTorque), Clamp(C.RcsZ, -V.RcsTorque, V.RcsTorque) };
		const FVec3 Torque = Add(GimbalTorque, Rcs);
		const double IP = PitchInertia(V, Mass), IR = RollInertia(V, Mass);

		FState N;
		N.V = Add(S.V, Scale(Accel, Dt));
		N.W = { S.W.X + Torque.X / IP * Dt, S.W.Y + Torque.Y / IR * Dt, S.W.Z + Torque.Z / IP * Dt };
		N.Q = IntegrateQuat(S.Q, N.W, Dt);
		N.P = Add(S.P, Scale(N.V, Dt));
		N.Propellant = Propellant;
		if (OutInfo)
		{
			const int ActiveEngines = Thrust > 0 ? Engines : 0;
			const double ActiveThrottle = Thrust > 0 ? Throttle : 0.0;
			OutInfo->Thrust = Thrust;
			OutInfo->Engines = ActiveEngines;
			OutInfo->Throttle = ActiveThrottle;
			OutInfo->EngineBitmask = ComputeEngineBitmask(V.Id, ActiveEngines, ActiveThrottle);
		}
		return N;
	}

	// --------------------------------------------------------------- Scoring
	static double Quality(double Ratio) { return Clamp(1 - Ratio, 0, 1); }

	FLandingScore ScoreLanding(const FLandingSample& Sample, const FLandingTolerances& Tol)
	{
		const double RV = std::fabs(Sample.VerticalSpeed) / Tol.MaxAbsVerticalSpeed;
		const double RH = Sample.HorizontalSpeed / Tol.MaxHorizontalSpeed;
		const double RT = Sample.TiltDeg / Tol.MaxTiltDeg;
		const double RP = Sample.PositionError / Tol.MaxPositionError;
		const double RA = std::fabs(Sample.BaseAltitude - Tol.Altitude) / Tol.AltitudeBand;
		FLandingScore Out;
		if (Sample.bCrashed) { Out.Reasons.push_back("hard impact"); }
		if (RV > 1) { Out.Reasons.push_back("vertical speed"); }
		if (RH > 1) { Out.Reasons.push_back("horizontal speed"); }
		if (RT > 1) { Out.Reasons.push_back("tilt"); }
		if (RP > 1) { Out.Reasons.push_back("position"); }
		if (RA > 1) { Out.Reasons.push_back("altitude"); }
		const double Mean = (Quality(RV) + Quality(RH) + Quality(RT) + Quality(RP) + Quality(RA)) / 5;
		Out.bSuccess = Out.Reasons.empty();
		Out.Score = static_cast<int>(std::lround((Out.bSuccess ? 1000.0 : 250.0) * Mean));
		Out.bCrashed = Sample.bCrashed;
		return Out;
	}

	// ------------------------------------------------------------- Autopilot
	static FVec3 LateralAccel(double Bx, double Bz, double Vx, double Vz, double H, bool bCatchLanding)
	{
		const double VMax = bCatchLanding ? (H < 22 ? 0.4 : H < 90 ? 2.2 : 5.0)
			: (H < 28 ? 0.65 : H < 90 ? 3.0 : H < 280 ? 7.0 : 9.0);
		const double VDesX = Clamp(-Bx / 4.5, -VMax, VMax);
		const double VDesZ = Clamp(-Bz / 4.5, -VMax, VMax);
		return { Clamp((VDesX - Vx) / 1.1, -4, 4), 0, Clamp((VDesZ - Vz) / 1.1, -4, 4) };
	}

	static FVec3 RotationVector(const FVec3& From, const FVec3& To)
	{
		const FVec3 C = Cross(From, To);
		const double S = Length(C);
		const double D = Clamp(Dot(From, To), -1, 1);
		const double Angle = std::atan2(S, D);
		if (S < 1e-8)
		{
			if (D > 0) { return {}; }
			const FVec3 Axis = std::fabs(From.Y) < 0.85 ? Cross(From, { 0, 1, 0 }) : Cross(From, { 1, 0, 0 });
			return Scale(Normalize(Axis), Pi);
		}
		return Scale(C, Angle / S);
	}

	void FAutopilot::PickThrottle(double DesiredThrust, double ThrustPerEngine, int& OutEngines, double& OutThrottle)
	{
		const FVehicleConstants& V = Target.Vehicle;
		OutEngines = 0;
		OutThrottle = 0;
		if (DesiredThrust <= 50) { return; }
		int N = 1;
		while (N < V.MaxLandingEngines && N * ThrustPerEngine < DesiredThrust) { ++N; }
		const double Full = N * ThrustPerEngine;
		const double MinT = V.MinThrottle * Full;
		if (DesiredThrust >= MinT)
		{
			OutEngines = N;
			OutThrottle = Clamp(DesiredThrust / Full, V.MinThrottle, 1);
			return;
		}
		// Below the throttle floor: pulse one engine at minimum throttle.
		const double Duty = DesiredThrust / MinT;
		const int Period = 8;
		const int OnSteps = std::max(1, static_cast<int>(std::lround(Clamp(Duty, 0, 1) * Period)));
		if (Tick % Period < OnSteps) { OutEngines = 1; OutThrottle = V.MinThrottle; }
	}

	FVec3 FAutopilot::RcsCommand(const FState& S, const FVec3& Nose, const FVec3& DesiredUp, double Mass) const
	{
		const FVehicleConstants& V = Target.Vehicle;
		const FVec3 ErrB = InverseRotateVec(S.Q, RotationVector(Nose, DesiredUp));
		const double Angle = Length(ErrB);
		const FVec3 Axis = Angle > 1e-6 ? Scale(ErrB, 1 / Angle) : FVec3{};
		const double RateMag = std::min(Angle > 0.35 ? 0.85 : 0.5, Angle * 2.6);
		const FVec3 WCmd = Scale(Axis, RateMag);
		const FVec3 WErr = Sub(WCmd, S.W);
		const double IP = PitchInertia(V, Mass), IR = RollInertia(V, Mass);
		const double MaxAlpha = 0.95 * V.RcsTorque / IP;
		FVec3 Alpha = Scale(WErr, 5.5);
		Alpha.Y = -4.5 * S.W.Y;
		const double ALen = Length(Alpha);
		if (ALen > MaxAlpha) { Alpha = Scale(Alpha, MaxAlpha / ALen); }
		return { Alpha.X * IP, Alpha.Y * IR, Alpha.Z * IP };
	}

	FControl FAutopilot::ActShipFullFlight(const FState& S, std::string& OutPhase)
	{
		// Ship full-flight suborbital profile (#27). All altitudes, switch thresholds,
		// throttles, flip timing/rates, and propellant budget are explicit game assumptions.
		constexpr double AscentThrottle = 0.55;      // game assumption: 6-engine pad ascent throttle
		constexpr double AscentCutoffAltM = 2800.0;  // game assumption: MECO base altitude (m)
		constexpr double AscentCutoffVyMs = 280.0;   // game assumption: MECO vertical speed (m/s)
		constexpr double CoastPitchVyMs = 50.0;      // game assumption: start pitching to belly-flop approaching apogee
		constexpr double BellyFlopEnterVyMs = -15.0; // game assumption: enter belly-flop phase past apogee
		constexpr double BellyFlopPitchDeg = 60.0;   // sourced target ~60 deg entry pitch/AoA
		constexpr double FlipStartAltM = 1150.0;     // game assumption: flip initiation height above target (m)
		constexpr double FlipThrottle = 0.45;        // game assumption: 3-engine flip-initiation throttle
		constexpr double Burn3To2VyMs = -38.0;       // game assumption: 3 -> 2 engine step-down Vy (m/s)
		constexpr long long MinBurn3Ticks = 180;     // game assumption: >= 1.5 s on 3 engines
		constexpr double Burn2To1VyMs = -14.0;       // game assumption: 2 -> 1 engine step-down Vy (m/s)
		constexpr long long MinBurn2Ticks = 144;     // game assumption: >= 1.2 s on 2 engines

		const FBodyConstants& Body = Target.Body;
		const FVehicleConstants& V = Target.Vehicle;
		const double Mass = V.DryMass + std::max(0.0, S.Propellant);
		const FKinematics K = ComputeKinematics(S, V.Height);
		const double H = K.Base.Y - Target.TargetBaseAlt;
		const double Bx = K.Base.X - Target.TargetX;
		const double Bz = K.Base.Z - Target.TargetZ;
		const double Vy = S.V.Y;
		const double Tilt = K.TiltRad;
		double TPer = 0.0, IspNow = 0.0;
		EnginePerformance(V.Engine, Body, std::max(0.0, K.Base.Y), TPer, IspNow);

		const double BellyRad = Rad(BellyFlopPitchDeg);
		const FVec3 BellyUp = { std::sin(BellyRad), std::cos(BellyRad), 0.0 };
		const FVec3 VerticalUp = { 0.0, 1.0, 0.0 };

		++StageTicks;
		auto AdvanceTo = [&](EShipFullFlightStage Next) {
			FullFlightStage = Next;
			StageTicks = 0;
		};

		FControl Out;
		FVec3 DesiredUp = VerticalUp;
		std::string Phase = "ascent";
		double AX = 0.0, AZ = 0.0;
		bool bApplyLateralGimbal = false;
		double GimbalThrustForMoment = 0.0;

		switch (FullFlightStage)
		{
		case EShipFullFlightStage::Ascent:
		{
			Phase = "ascent";
			Out.bAllowFullCluster = true;
			Out.Engines = V.EngineCount; // 6 engines: 3 SL + 3 RVac
			Out.Throttle = AscentThrottle;
			DesiredUp = VerticalUp;
			AX = Clamp((-Bx * 0.04 - S.V.X * 0.4), -1.5, 1.5);
			AZ = Clamp((-Bz * 0.04 - S.V.Z * 0.4), -1.5, 1.5);
			bApplyLateralGimbal = true;
			double SlT = 0.0, SlI = 0.0, VacT = 0.0, VacI = 0.0;
			EnginePerformance(GRaptorSL, Body, std::max(0.0, K.Base.Y), SlT, SlI);
			EnginePerformance(GRaptorVac, Body, std::max(0.0, K.Base.Y), VacT, VacI);
			GimbalThrustForMoment = Out.Throttle * (3.0 * SlT + 3.0 * VacT);
			if (K.Base.Y >= AscentCutoffAltM || Vy >= AscentCutoffVyMs)
			{
				AdvanceTo(EShipFullFlightStage::Coast);
			}
			break;
		}
		case EShipFullFlightStage::Coast:
		{
			Phase = "coast";
			Out.Engines = 0;
			Out.Throttle = 0.0;
			DesiredUp = (Vy <= CoastPitchVyMs) ? BellyUp : VerticalUp;
			if (Vy <= BellyFlopEnterVyMs)
			{
				AdvanceTo(EShipFullFlightStage::BellyFlop);
			}
			break;
		}
		case EShipFullFlightStage::BellyFlop:
		{
			Phase = "belly_flop";
			Out.Engines = 0;
			Out.Throttle = 0.0;
			DesiredUp = BellyUp;
			if (H <= FlipStartAltM && Vy < 0.0)
			{
				AdvanceTo(EShipFullFlightStage::Flip3);
			}
			break;
		}
		case EShipFullFlightStage::Flip3:
		{
			DesiredUp = VerticalUp;
			Out.Engines = 3; // 3 sea-level Raptors
			if (Tilt < 0.14) { bFlipComplete = true; }
			if (!bFlipComplete && Tilt > 0.25)
			{
				Phase = "flip";
				Out.Throttle = FlipThrottle;
			}
			else
			{
				Phase = bFlipComplete ? "burn_3" : "flip";
				const double AMax3 = 3.0 * TPer / Mass;
				const double ANetMax3 = std::max(0.5, AMax3 - Body.G);
				const double ANetY = Clamp((Burn3To2VyMs - Vy) / 0.8 + 4.0, 2.0, ANetMax3 * 0.75);
				const double DesiredThrust = std::max(0.0, (ANetY + Body.G) * Mass);
				Out.Throttle = Clamp(DesiredThrust / (3.0 * TPer), V.MinThrottle, 1.0);
				const FVec3 L = LateralAccel(Bx, Bz, S.V.X, S.V.Z, H, Target.bCatch);
				AX = L.X;
				AZ = L.Z;
				bApplyLateralGimbal = true;
			}
			GimbalThrustForMoment = Out.Engines * Out.Throttle * TPer;
			if (bFlipComplete && StageTicks >= MinBurn3Ticks && Vy >= Burn3To2VyMs)
			{
				AdvanceTo(EShipFullFlightStage::Burn2);
			}
			break;
		}
		case EShipFullFlightStage::Burn2:
		{
			Phase = "burn_2";
			DesiredUp = VerticalUp;
			Out.Engines = 2; // 2 sea-level Raptors
			const double AMax2 = 2.0 * TPer / Mass;
			const double ANetMax2 = std::max(0.4, AMax2 - Body.G);
			const double ANetY = Clamp((Burn2To1VyMs - Vy) / 1.0 + 3.0, 1.5, ANetMax2 * 0.80);
			const double DesiredThrust = std::max(0.0, (ANetY + Body.G) * Mass);
			Out.Throttle = Clamp(DesiredThrust / (2.0 * TPer), V.MinThrottle, 1.0);
			const FVec3 L = LateralAccel(Bx, Bz, S.V.X, S.V.Z, H, Target.bCatch);
			AX = L.X;
			AZ = L.Z;
			bApplyLateralGimbal = true;
			GimbalThrustForMoment = Out.Engines * Out.Throttle * TPer;
			if (StageTicks >= MinBurn2Ticks && Vy >= Burn2To1VyMs)
			{
				AdvanceTo(EShipFullFlightStage::Burn1);
			}
			break;
		}
		case EShipFullFlightStage::Burn1:
		{
			const bool bCatchLanding = Target.bCatch;
			DesiredUp = VerticalUp;
			Out.Engines = 1; // 1 sea-level Raptor
			const double AMax1 = TPer / Mass;
			const double ANetMax1 = std::max(0.3, AMax1 - Body.G);
			double ANetY = 0.0;
			if (H > (bCatchLanding ? 20.0 : 28.0) || std::fabs(Vy) > 6.0)
			{
				Phase = "burn_1";
				const double APlan1 = Clamp(0.45 * ANetMax1, 1.2, 3.8);
				const double VDes = -std::sqrt(2.0 * APlan1 * std::max(H, 0.4));
				ANetY = Clamp(APlan1 + (VDes - Vy) / 0.45, -1.5, ANetMax1 * 0.92);
			}
			else
			{
				Phase = bCatchLanding ? "catch" : "flare";
				const double VDes = bCatchLanding
					? Clamp(-0.28 * H, -1.0, 1.5)
					: -Clamp(0.16 + 0.045 * std::max(H, 0.0), 0.22, 1.6);
				ANetY = Clamp((VDes - Vy) / 0.32, -2.5, ANetMax1 * 0.92);
			}
			const double DesiredThrust = std::max(0.0, (ANetY + Body.G) * Mass);
			Out.Throttle = Clamp(DesiredThrust / TPer, V.MinThrottle, 1.0);
			const FVec3 L = LateralAccel(Bx, Bz, S.V.X, S.V.Z, H, bCatchLanding);
			AX = L.X;
			AZ = L.Z;
			bApplyLateralGimbal = true;
			GimbalThrustForMoment = Out.Engines * Out.Throttle * TPer;
			break;
		}
		}

		if (bApplyLateralGimbal && GimbalThrustForMoment > 200.0)
		{
			const double AVert = std::max(0.4, GimbalThrustForMoment / Mass);
			const double SinLim = 0.72 * V.RcsTorque / (GimbalThrustForMoment * (V.Height / 2.0));
			const double GAllow = std::min(V.MaxGimbal, std::asin(Clamp(SinLim, 0.0, 0.99)));
			const double ACap = AVert * std::sin(GAllow);
			const double Mag = std::sqrt(AX * AX + AZ * AZ);
			const double Sc = (Mag > ACap && Mag > 0.0) ? ACap / Mag : 1.0;
			const FVec3 DirW = Normalize({ AX * Sc, AVert, AZ * Sc });
			const FVec3 DirB = InverseRotateVec(S.Q, DirW);
			Out.GimbalX = std::asin(Clamp(DirB.Z, -1.0, 1.0));
			Out.GimbalZ = std::atan2(-DirB.X, std::max(0.2, DirB.Y));
			const double GMag = std::sqrt(Out.GimbalX * Out.GimbalX + Out.GimbalZ * Out.GimbalZ);
			if (GMag > GAllow) { Out.GimbalX *= GAllow / GMag; Out.GimbalZ *= GAllow / GMag; }
		}

		const FVec3 Pd = RcsCommand(S, K.Nose, DesiredUp, Mass);
		const FVec3 Moment = GimbalMoment(V.Height, GimbalThrustForMoment, Out.GimbalX, Out.GimbalZ);
		const double Lim = V.RcsTorque;
		Out.RcsX = Clamp(Pd.X - Moment.X, -Lim, Lim);
		Out.RcsY = Clamp(Pd.Y - Moment.Y, -Lim, Lim);
		Out.RcsZ = Clamp(Pd.Z - Moment.Z, -Lim, Lim);
		OutPhase = Phase;
		return Out;
	}

	FControl FAutopilot::ActBoosterFullFlight(const FState& S, std::string& OutPhase)
	{
		// SpaceX Starship Flight 5 (Booster 12, Oct 13, 2024) secondary-source webcast timeline:
		//   https://en.wikipedia.org/wiki/Starship_flight_test_5 (citing SpaceX.com & Jonathan's Space Report No. 838)
		//   T+00:00:02 (  2.0 s) Liftoff (33 engines, clamp release, QD swing-away, deluge steam)
		//   T+00:01:02 ( 62.0 s) Max-Q throttle down
		//   T+00:02:35 (155.0 s) MECO / hot-staging start (3 center engines)
		//   T+00:02:40 (160.0 s) Hot-staging separation (3 center engines)
		//   T+00:02:45 (165.0 s) Boostback burn start (13 engines)
		//   T+00:03:41 (221.0 s) Boostback burn shutdown (0 engines, coast/entry)
		//   T+00:06:30 (390.0 s) Landing burn start (13 -> 5 -> 3 engines)
		//   T+00:06:54 (414.0 s) Landing burn shutdown and tower-arm catch (0 engines)
		// All guidance gains, pitch schedules, and transition speeds below are game assumptions.
		constexpr double ClampReleaseTimeS = 2.0;
		constexpr double LiftoffEndTimeS = 10.0;
		constexpr double MaxQTimeS = 62.0;
		constexpr double MecoTimeS = 155.0;
		constexpr double BoostbackStartTimeS = 165.0;
		constexpr double BoostbackEndTimeS = 221.0;
		constexpr double LandingBurnStartTimeS = 390.0;
		constexpr double AscentPitchMaxDeg = 50.0; // game assumption

		const FBodyConstants& Body = Target.Body;
		const FVehicleConstants& V = Target.Vehicle;
		const double Mass = V.DryMass + std::max(0.0, S.Propellant);
		const FKinematics K = ComputeKinematics(S, V.Height);
		const double H = K.Base.Y - Target.TargetBaseAlt;
		const double Bx = K.Base.X - Target.TargetX;
		const double Bz = K.Base.Z - Target.TargetZ;
		const double Vy = S.V.Y;
		const double T = static_cast<double>(Tick - 1) * FixedDt;

		double TPer = 0.0, IspNow = 0.0;
		EnginePerformance(V.Engine, Body, std::max(0.0, K.Base.Y), TPer, IspNow);

		++StageTicks;
		auto AdvanceTo = [&](EBoosterFullFlightStage Next)
		{
			BoosterStage = Next;
			StageTicks = 0;
		};

		FControl Out;
		std::string Phase = "liftoff";
		FVec3 DesiredUp = { 0.0, 1.0, 0.0 };
		double AX = 0.0, AZ = 0.0;
		bool bApplyLateralGimbal = false;
		double GimbalThrustForMoment = 0.0;

		switch (BoosterStage)
		{
		case EBoosterFullFlightStage::Liftoff:
		{
			Phase = "liftoff";
			Out.Engines = 33;
			Out.bAllowFullCluster = true;
			DesiredUp = { 0.0, 1.0, 0.0 };
			Out.Throttle = (T < ClampReleaseTimeS) ? 0.42 : 0.45;
			if (T >= LiftoffEndTimeS)
			{
				AdvanceTo(EBoosterFullFlightStage::Ascent);
			}
			break;
		}
		case EBoosterFullFlightStage::Ascent:
		{
			Phase = "ascent";
			Out.Engines = 33;
			Out.bAllowFullCluster = true;
			const double PitchFrac = Clamp((T - LiftoffEndTimeS) / 95.0, 0.0, 1.0);
			const double PitchRad = Rad(AscentPitchMaxDeg * PitchFrac);
			DesiredUp = { std::sin(PitchRad), std::cos(PitchRad), 0.0 };

			const double FracT = Clamp((T - ClampReleaseTimeS) / (MecoTimeS - ClampReleaseTimeS), 0.0, 1.0);
			double Thr = 0.45 - 0.049 * FracT;
			const double Dq = (T - MaxQTimeS) / 7.5;
			Thr -= 0.030 * std::exp(-0.5 * Dq * Dq);
			Out.Throttle = Clamp(Thr, V.MinThrottle, 1.0);

			if (T >= MecoTimeS)
			{
				AdvanceTo(EBoosterFullFlightStage::HotStaging);
			}
			break;
		}
		case EBoosterFullFlightStage::HotStaging:
		{
			Phase = "hot_staging";
			Out.Engines = 3; // 3 center engines during hot-staging (MECO -> stage sep -> flip)
			Out.Throttle = V.MinThrottle;
			const double Frac = Clamp((T - MecoTimeS) / (BoostbackStartTimeS - MecoTimeS), 0.0, 1.0);
			const double AngRad = Rad(AscentPitchMaxDeg * (1.0 - Frac) - 93.0 * Frac);
			DesiredUp = { std::sin(AngRad), std::cos(AngRad), 0.0 };
			if (T >= BoostbackStartTimeS)
			{
				AdvanceTo(EBoosterFullFlightStage::Boostback);
			}
			break;
		}
		case EBoosterFullFlightStage::Boostback:
		{
			Phase = "boostback";
			Out.Engines = 13; // 3 center + 10 middle ring
			const double BbRem = std::max(1.5, BoostbackEndTimeS - T);
			const double RemToBurn = std::max(15.0, 337.35 - T);
			const double WantVx = -Bx / RemToBurn;
			const double WantVz = -Bz / RemToBurn;
			const double ErrVx = WantVx - S.V.X;
			const double ErrVz = WantVz - S.V.Z;

			const double RemTo390 = std::max(15.0, LandingBurnStartTimeS - T);
			const double PredAlt390 = K.Base.Y + S.V.Y * RemTo390 - 0.5 * Body.G * RemTo390 * RemTo390;
			const double AltErr = -63200.0 - PredAlt390;
			const double WantNy = Clamp(AltErr / 120000.0, -0.40, 0.12);

			const double DirX = (ErrVx < 0.0) ? -1.0 : 0.0;
			const double DirZ = Clamp(ErrVz / 400.0, -0.2, 0.2);
			DesiredUp = Normalize({ DirX, WantNy, DirZ });
			if (ErrVx >= 0.0)
			{
				DesiredUp = { 0.0, 1.0, 0.0 };
			}

			const double MaxAx = (13.0 * TPer * std::max(0.2, std::fabs(DesiredUp.X))) / Mass;
			const double WantAx = std::max(0.0, -ErrVx / BbRem);
			Out.Throttle = Clamp(WantAx / std::max(1e-3, MaxAx), V.MinThrottle, 1.0);
			if (T >= BoostbackEndTimeS)
			{
				AdvanceTo(EBoosterFullFlightStage::Coast);
			}
			break;
		}
		case EBoosterFullFlightStage::Coast:
		{
			Phase = "coast";
			Out.Engines = 0;
			Out.Throttle = 0.0;
			if (Vy < -20.0 && K.Base.Y < 15000.0 && K.Base.Y > 1100.0)
			{
				// Aerodynamic entry braking: pitch to ~26-38 deg AoA so broadside drag slows terminal speed
				// to ~300-380 m/s by T = 390 s (T+00:06:30) at ~3.0-4.0 km altitude.
				const double RemT = std::max(1.0, LandingBurnStartTimeS - T);
				const double DesiredVy = -(K.Base.Y - 1250.0) / RemT;
				const double SpeedBrake = Clamp((-Vy - 280.0) / 350.0, 0.0, 1.0);
				const double TimeBrake = Clamp((DesiredVy - Vy) / 120.0, 0.0, 1.0);
				const double Brake = std::max(SpeedBrake * 0.55, TimeBrake);
				const double AoaRad = Rad(6.0 + 36.0 * Brake);
				const FVec3 Retro = Normalize({ -S.V.X, -S.V.Y, -S.V.Z });
				// Keep nose tilted near upright in the final 4 s before landing burn ignition
				if (RemT < 4.0)
				{
					DesiredUp = { 0.0, 1.0, 0.0 };
				}
				else
				{
					const double SignX = (S.V.X <= 0.0) ? -1.0 : 1.0;
					DesiredUp = Normalize({ Retro.X + SignX * std::sin(AoaRad), std::max(0.35, Retro.Y), Retro.Z });
				}
			}
			else
			{
				DesiredUp = { 0.0, 1.0, 0.0 };
			}

			if (T >= LandingBurnStartTimeS)
			{
				AdvanceTo(EBoosterFullFlightStage::LandingBurn13);
			}
			break;
		}
		case EBoosterFullFlightStage::LandingBurn13:
		{
			Phase = "landing_burn_13";
			Out.Engines = 13; // 3 center + 10 middle ring
			DesiredUp = { 0.0, 1.0, 0.0 };
			const double AMax13 = 13.0 * TPer / Mass;
			const double ANetMax13 = std::max(1.0, AMax13 - Body.G);
			const double TargetVy = -105.0;
			const double RemH = std::max(150.0, H - 450.0);
			const double ReqDecel = (Vy < TargetVy) ? ((Vy * Vy - TargetVy * TargetVy) / (2.0 * RemH)) : 2.0;
			const double ANetY = Clamp(ReqDecel, 3.0, ANetMax13 * 0.92);
			const double DesiredThrust = std::max(0.0, (ANetY + Body.G) * Mass);
			Out.Throttle = Clamp(DesiredThrust / (13.0 * TPer), V.MinThrottle, 1.0);

			const double Tgo = Clamp(H / std::max(30.0, -Vy), 4.0, 24.0);
			const double WantVx = Clamp(-Bx / (Tgo * 0.65), -140.0, 140.0);
			const double WantVz = Clamp(-Bz / (Tgo * 0.65), -140.0, 140.0);
			AX = Clamp((WantVx - S.V.X) / 2.2, -24.0, 24.0);
			AZ = Clamp((WantVz - S.V.Z) / 2.2, -24.0, 24.0);
			const double ThrustAcc = std::max(10.0, (13.0 * Out.Throttle * TPer) / Mass);
			DesiredUp = Normalize({ Clamp(AX / ThrustAcc, -0.28, 0.28), 1.0, Clamp(AZ / ThrustAcc, -0.28, 0.28) });
			bApplyLateralGimbal = true;
			GimbalThrustForMoment = 13.0 * Out.Throttle * TPer;

			if (StageTicks >= 480 && Vy >= -110.0)
			{
				AdvanceTo(EBoosterFullFlightStage::LandingBurn5);
			}
			break;
		}
		case EBoosterFullFlightStage::LandingBurn5:
		{
			Phase = "landing_burn_5";
			Out.Engines = 5; // 3 center + 2 opposite middle ring
			const double AMax5 = 5.0 * TPer / Mass;
			const double ANetMax5 = std::max(0.8, AMax5 - Body.G);
			const double TargetVy = -32.0;
			const double RemH = std::max(60.0, H - 140.0);
			const double ReqDecel = (Vy < TargetVy) ? ((Vy * Vy - TargetVy * TargetVy) / (2.0 * RemH)) : 1.8;
			const double ANetY = Clamp(ReqDecel, 2.0, ANetMax5 * 0.90);
			const double DesiredThrust = std::max(0.0, (ANetY + Body.G) * Mass);
			Out.Throttle = Clamp(DesiredThrust / (5.0 * TPer), V.MinThrottle, 1.0);

			const double Tgo = Clamp(H / std::max(12.0, -Vy), 3.0, 12.0);
			const double WantVx = Clamp(-Bx / (Tgo * 0.60), -45.0, 45.0);
			const double WantVz = Clamp(-Bz / (Tgo * 0.60), -45.0, 45.0);
			AX = Clamp((WantVx - S.V.X) / 1.5, -10.0, 10.0);
			AZ = Clamp((WantVz - S.V.Z) / 1.5, -10.0, 10.0);
			const double ThrustAcc = std::max(8.0, (5.0 * Out.Throttle * TPer) / Mass);
			DesiredUp = Normalize({ Clamp(AX / ThrustAcc, -0.25, 0.25), 1.0, Clamp(AZ / ThrustAcc, -0.25, 0.25) });
			bApplyLateralGimbal = true;
			GimbalThrustForMoment = 5.0 * Out.Throttle * TPer;

			if (StageTicks >= 300 && Vy >= -34.0)
			{
				AdvanceTo(EBoosterFullFlightStage::LandingBurn3);
			}
			break;
		}
		case EBoosterFullFlightStage::LandingBurn3:
		{
			Phase = (H <= 25.0) ? "catch" : "landing_burn_3";
			Out.Engines = 3; // 3 center engines
			DesiredUp = { 0.0, 1.0, 0.0 };
			const double AMax3 = 3.0 * TPer / Mass;
			const double ANetMax3 = std::max(0.4, AMax3 - Body.G);

			double TargetVy = -0.35;
			if (H > 20.0) { TargetVy = -Clamp(H * 0.28, 5.5, 32.0); }
			else if (H > 2.5) { TargetVy = -Clamp(H * 0.38, 0.75, 6.2); }
			else { TargetVy = Clamp(-H * 0.75, -0.45, 0.45); }

			const double ANetY = Clamp((TargetVy - Vy) / 0.65, -Body.G * 0.6, ANetMax3);
			const double DesiredThrust = std::max(0.0, (ANetY + Body.G) * Mass);
			Out.Throttle = Clamp(DesiredThrust / (3.0 * TPer), V.MinThrottle, 1.0);

			const FVec3 L = LateralAccel(Bx, Bz, S.V.X, S.V.Z, H, true);
			AX = L.X;
			AZ = L.Z;
			const double ThrustAcc = std::max(6.0, (3.0 * Out.Throttle * TPer) / Mass);
			if (H > 12.0)
			{
				DesiredUp = Normalize({ Clamp(AX / ThrustAcc, -0.14, 0.14), 1.0, Clamp(AZ / ThrustAcc, -0.14, 0.14) });
			}
			bApplyLateralGimbal = true;
			GimbalThrustForMoment = 3.0 * Out.Throttle * TPer;
			break;
		}
		}

		if (bApplyLateralGimbal && Out.Engines > 0 && Out.Throttle >= V.MinThrottle)
		{
			const double ThrustMag = Out.Engines * Out.Throttle * TPer;
			const double ThrustAcc = std::max(1.0, ThrustMag / Mass);
			const FVec3 DirW = Normalize({ AX / ThrustAcc, 1.0, AZ / ThrustAcc });
			const FVec3 DirB = InverseRotateVec(S.Q, DirW);
			const double MaxRcsSafeGimbal = (V.RcsTorque * 0.55) / std::max(1.0, (V.Height * 0.5) * ThrustMag);
			const double GAllow = std::min({ V.MaxGimbal, 0.16, MaxRcsSafeGimbal });
			Out.GimbalX = std::asin(Clamp(DirB.Z, -1.0, 1.0));
			Out.GimbalZ = std::atan2(-DirB.X, std::max(0.2, DirB.Y));
			const double GMag = std::sqrt(Out.GimbalX * Out.GimbalX + Out.GimbalZ * Out.GimbalZ);
			if (GMag > GAllow) { Out.GimbalX *= GAllow / GMag; Out.GimbalZ *= GAllow / GMag; }
		}

		const FVec3 Pd = RcsCommand(S, K.Nose, DesiredUp, Mass);
		const FVec3 Moment = GimbalMoment(V.Height, GimbalThrustForMoment, Out.GimbalX, Out.GimbalZ);
		const double Lim = V.RcsTorque;
		Out.RcsX = Clamp(Pd.X - Moment.X, -Lim, Lim);
		Out.RcsY = Clamp(Pd.Y - Moment.Y, -Lim, Lim);
		Out.RcsZ = Clamp(Pd.Z - Moment.Z, -Lim, Lim);
		OutPhase = Phase;
		return Out;
	}

	FControl FAutopilot::Act(const FState& S, std::string& OutPhase)
	{
		++Tick;
		if (Target.MissionMode == EMissionMode::ShipFullFlight)
		{
			return ActShipFullFlight(S, OutPhase);
		}
		if (Target.MissionMode == EMissionMode::BoosterFullFlight)
		{
			return ActBoosterFullFlight(S, OutPhase);
		}
		const FBodyConstants& Body = Target.Body;
		const FVehicleConstants& V = Target.Vehicle;
		const double Mass = V.DryMass + std::max(0.0, S.Propellant);
		const FKinematics K = ComputeKinematics(S, V.Height);
		const double H = K.Base.Y - Target.TargetBaseAlt;
		const double Bx = K.Base.X - Target.TargetX;
		const double Bz = K.Base.Z - Target.TargetZ;
		double TPer = 0, IspNow = 0;
		EnginePerformance(V.Engine, Body, std::max(0.0, K.Base.Y), TPer, IspNow);
		const double AMax = V.MaxLandingEngines * TPer / Mass;
		const double ANetMax = std::max(0.3, AMax - Body.G);
		const double Vy = S.V.Y;
		const double APlan = Clamp(0.4 * ANetMax, 1.6, 6.5);
		const double HStop = Vy < 0 ? Vy * Vy / (2 * APlan) : 0;
		const double HIgnite = HStop * 1.15 + 40;
		const double Tilt = K.TiltRad;
		const double HorizSpd = std::sqrt(S.V.X * S.V.X + S.V.Z * S.V.Z);

		if (Flipping < 0) { Flipping = Tilt > 0.2 ? 1 : 0; }
		if (Tilt < 0.07) { Flipping = 0; }

		const bool bCatchLanding = Target.bCatch;
		std::string Phase = "coast";
		double ANetY = -Body.G, AX = 0, AZ = 0;
		bool bWantThrust = false;

		if (Flipping == 1 && H > 45) { Phase = "flip"; }
		else if (H > HIgnite + 60 && HorizSpd > 0.8)
		{
			Phase = "divert";
			ANetY = Clamp((std::min(-6.0, Vy * 0.15) - Vy) / 2, -2, 3);
			AX = Clamp(-S.V.X / 0.7, -6, 6);
			AZ = Clamp(-S.V.Z / 0.7, -6, 6);
			bWantThrust = true;
		}
		else if (H > HIgnite) { Phase = "coast"; }
		else if (H > (bCatchLanding ? 16 : 24) || std::fabs(Vy) > 6)
		{
			Phase = "burn";
			const double VDes = -std::sqrt(2 * APlan * std::max(H, 0.4));
			ANetY = Clamp(APlan + (VDes - Vy) / 0.45, -1, ANetMax * 0.88);
			const FVec3 L = LateralAccel(Bx, Bz, S.V.X, S.V.Z, H, bCatchLanding);
			AX = L.X; AZ = L.Z;
			bWantThrust = true;
		}
		else
		{
			Phase = bCatchLanding ? "catch" : "flare";
			const double VDes = bCatchLanding ? Clamp(-0.28 * H, -1, 1.5) : -Clamp(0.16 + 0.045 * std::max(H, 0.0), 0.22, 1.6);
			ANetY = Clamp((VDes - Vy) / 0.32, -2.5, ANetMax * 0.85);
			const FVec3 L = LateralAccel(Bx, Bz, S.V.X, S.V.Z, H, bCatchLanding);
			AX = L.X; AZ = L.Z;
			bWantThrust = true;
		}

		const double HFull = Vy < 0 ? Vy * Vy / (2 * std::max(0.4, ANetMax * 0.8)) : 0;
		if (Vy < -5 && H > 0 && H < HFull * 1.08 && Phase != "flip")
		{
			if (Phase != "catch" && Phase != "flare") { Phase = "burn"; }
			ANetY = std::max(ANetY, std::min(APlan * 1.3, ANetMax * 0.8));
			bWantThrust = true;
		}

		const FVec3 DesiredUp = { 0, 1, 0 };
		FControl Out;
		if (bWantThrust && Dot(K.Nose, DesiredUp) > std::cos(0.35))
		{
			const double ATy = std::max(0.0, ANetY + Body.G);
			PickThrottle(ATy * Mass, TPer, Out.Engines, Out.Throttle);
			const double TActual = Out.Engines * Out.Throttle * TPer;
			if (TActual > 200)
			{
				const double AVert = std::max(0.4, TActual / Mass);
				const double SinLim = 0.72 * V.RcsTorque / (TActual * (V.Height / 2));
				const double GAllow = std::min(V.MaxGimbal, std::asin(Clamp(SinLim, 0, 0.99)));
				const double ACap = AVert * std::sin(GAllow);
				const double Mag = std::sqrt(AX * AX + AZ * AZ);
				const double Sc = (Mag > ACap && Mag > 0) ? ACap / Mag : 1;
				const FVec3 DirW = Normalize({ AX * Sc, AVert, AZ * Sc });
				const FVec3 DirB = InverseRotateVec(S.Q, DirW);
				Out.GimbalX = std::asin(Clamp(DirB.Z, -1, 1));
				Out.GimbalZ = std::atan2(-DirB.X, std::max(0.2, DirB.Y));
				const double GMag = std::sqrt(Out.GimbalX * Out.GimbalX + Out.GimbalZ * Out.GimbalZ);
				if (GMag > GAllow) { Out.GimbalX *= GAllow / GMag; Out.GimbalZ *= GAllow / GMag; }
			}
		}

		const FVec3 Pd = RcsCommand(S, K.Nose, DesiredUp, Mass);
		const FVec3 Moment = GimbalMoment(V.Height, Out.Engines * Out.Throttle * TPer, Out.GimbalX, Out.GimbalZ);
		const double Lim = V.RcsTorque;
		Out.RcsX = Clamp(Pd.X - Moment.X, -Lim, Lim);
		Out.RcsY = Clamp(Pd.Y - Moment.Y, -Lim, Lim);
		Out.RcsZ = Clamp(Pd.Z - Moment.Z, -Lim, Lim);
		OutPhase = Phase;
		return Out;
	}

	// -------------------------------------------------------------- Scenario
	struct FStart { double BaseAlt, Vy, Vx, Vz, OffX, OffZ, PitchDeg, Propellant; };

	// game assumption: terminal-descent start states and propellant left (not full tanks). Ported from PR #2.
	static const FStart GStarts[2][3] = {
		{ { 2800, -45, 6, 2, 16, -10, 72, 140000 }, { 2200, -28, 3, -2, 12, 8, 16, 50000 }, { 2600, -36, 4, 2, 14, 8, 50, 110000 } },
		{ { 1500, -38, 6, 3, 22, 14, 10, 200000 }, { 1600, -22, 3, 2, 10, -8, 8, 80000 }, { 1600, -28, 3, -2, 12, 6, 8, 140000 } },
	};

	FScenario MakeScenario(EVehicle Vehicle, EBody Body, double PadX, double PadZ, bool bPadHasTower, bool bPadShipCatch)
	{
		FScenario Sc;
		Sc.VehicleId = Vehicle;
		Sc.BodyId = Body;
		Sc.Vehicle = GetVehicle(Vehicle);
		// The lunar ship lands on its vacuum Raptors (no air; game assumption on which engines light).
		if (Vehicle == EVehicle::Ship && Body == EBody::Moon) { Sc.Vehicle.Engine = GRaptorVac; }
		Sc.bCatch = Body == EBody::Earth && bPadHasTower && (Vehicle == EVehicle::Booster || bPadShipCatch);
		Sc.TargetBaseAlt = Sc.bCatch ? CatchBaseAltitude(Sc.Vehicle) : 0;
		Sc.TargetX = PadX;
		Sc.TargetZ = PadZ;
		const FStart& St = GStarts[static_cast<int>(Vehicle)][static_cast<int>(Body)];
		const FQuat4 Q = QuatAxisAngle({ 0, 0, 1 }, -Rad(St.PitchDeg));
		const FVec3 Nose = RotateVec(Q, { 0, 1, 0 });
		const double Half = Sc.Vehicle.Height / 2;
		Sc.Initial.P = { PadX + St.OffX + Nose.X * Half, St.BaseAlt + Nose.Y * Half, PadZ + St.OffZ + Nose.Z * Half };
		Sc.Initial.V = { St.Vx, St.Vy, St.Vz };
		Sc.Initial.Q = Q;
		Sc.Initial.W = {};
		Sc.Initial.Propellant = St.Propellant;
		Sc.Tolerances = Sc.bCatch ? CatchTolerances() : PadTolerances();
		Sc.Tolerances.Altitude = Sc.TargetBaseAlt;
		return Sc;
	}

	FScenario MakeShipFullFlightScenario(EBody Body, double PadX, double PadZ, bool bPadHasTower, bool bPadShipCatch)
	{
		FScenario Sc;
		Sc.VehicleId = EVehicle::Ship;
		Sc.BodyId = Body;
		Sc.Vehicle = GetVehicle(EVehicle::Ship);
		Sc.MissionMode = EMissionMode::ShipFullFlight;
		Sc.bCatch = Body == EBody::Earth && bPadHasTower && bPadShipCatch;
		Sc.TargetBaseAlt = Sc.bCatch ? CatchBaseAltitude(Sc.Vehicle) : 0.0;
		Sc.TargetX = PadX;
		Sc.TargetZ = PadZ;
		// Upright on the launch pad at BaseAlt = 0 m.
		const double Half = Sc.Vehicle.Height / 2.0;
		Sc.Initial.P = { PadX, Half, PadZ };
		Sc.Initial.V = { 0.0, 0.0, 0.0 };
		Sc.Initial.Q = { 1.0, 0.0, 0.0, 0.0 };
		Sc.Initial.W = { 0.0, 0.0, 0.0 };
		// game assumption: 110 t suborbital full-flight propellant load (~6.9% of 1,600 t orbital capacity)
		// so the Ship launches on 6 engines (3 SL + 3 RVac), climbs to suborbital apogee, and arrives at
		// the 3 -> 2 -> 1 landing burn light enough for a continuous 1-engine flare/catch without pulsing.
		Sc.Initial.Propellant = 110000.0;
		Sc.Tolerances = Sc.bCatch ? CatchTolerances() : PadTolerances();
		Sc.Tolerances.Altitude = Sc.TargetBaseAlt;
		return Sc;
	}

	FScenario MakeBoosterFullFlightScenario(EBody Body, double PadX, double PadZ, bool bPadHasTower)
	{
		FScenario Sc;
		Sc.VehicleId = EVehicle::Booster;
		Sc.BodyId = Body;
		Sc.Vehicle = GetVehicle(EVehicle::Booster);
		Sc.MissionMode = EMissionMode::BoosterFullFlight;
		Sc.bCatch = Body == EBody::Earth && bPadHasTower;
		Sc.TargetBaseAlt = Sc.bCatch ? CatchBaseAltitude(Sc.Vehicle) : 0.0;
		Sc.TargetX = PadX;
		Sc.TargetZ = PadZ;
		// Upright on the OLM at BaseAlt = 0 m.
		const double Half = Sc.Vehicle.Height / 2.0;
		Sc.Initial.P = { PadX, Half, PadZ };
		Sc.Initial.V = { 0.0, 0.0, 0.0 };
		Sc.Initial.Q = { 1.0, 0.0, 0.0, 0.0 };
		Sc.Initial.W = { 0.0, 0.0, 0.0 };
		// game assumption: 2,350 t solo-booster propellant load (64.4% of 3,650 t Block 3 capacity)
		// sized so the booster without an attached Starship upper-stage mass matches Flight 5's ~65-69 km
		// staging altitude, 56 s 13-engine boostback, and 13 -> 5 -> 3 landing burn propellant margin.
		Sc.Initial.Propellant = 2350000.0;
		Sc.Tolerances = Sc.bCatch ? CatchTolerances() : PadTolerances();
		Sc.Tolerances.Altitude = Sc.TargetBaseAlt;
		return Sc;
	}

	const char* OutcomeName(EOutcome O)
	{
		switch (O)
		{
		case EOutcome::Touchdown: return "Landed";
		case EOutcome::HardImpact: return "Hard impact";
		case EOutcome::Catch: return "Caught";
		case EOutcome::MissedChopsticks: return "Missed the chopsticks";
		case EOutcome::TimedOut: return "Timed out";
		default: return "Flying";
		}
	}

	// ---------------------------------------------------------- Flight loop
	static const double HardImpactSpeed = 8.0; // game assumption, m/s

	FFlightSession::FFlightSession(const FScenario& InScenario)
		: Scenario(InScenario)
		, Pilot(FGuidanceTarget{ GetBody(InScenario.BodyId), InScenario.Vehicle, InScenario.TargetX, InScenario.TargetZ, InScenario.TargetBaseAlt, InScenario.bCatch, InScenario.MissionMode })
		, State(InScenario.Initial)
		, bArmedForLanding(InScenario.MissionMode == EMissionMode::Descent)
	{
		if (Scenario.MissionMode == EMissionMode::BoosterFullFlight)
		{
			PadState.bClampReleased = false;
			PadState.ClampReleaseTimeS = -1.0;
			PadState.QdSwingAngleDeg = 0.0;
			PadState.bQdSwungAway = false;
			PadState.QdSwingTimeS = -1.0;
			PadState.bDelugeActive = true;
			PadState.DelugeIntensity = 1.0;
			PadState.DelugeStartTimeS = 0.0;
			PadState.ChopstickArmClosure = 0.0;
			PadState.bArmsClosed = false;
			PadState.CatchTimeS = -1.0;
		}
	}

	FLandingSample FFlightSession::Sample(bool bCrashed) const
	{
		const FKinematics K = ComputeKinematics(State, Scenario.Vehicle.Height);
		FLandingSample S;
		S.VerticalSpeed = K.BaseVel.Y;
		S.HorizontalSpeed = std::sqrt(K.BaseVel.X * K.BaseVel.X + K.BaseVel.Z * K.BaseVel.Z);
		S.TiltDeg = Deg(K.TiltRad);
		const double Dx = K.Base.X - Scenario.TargetX, Dz = K.Base.Z - Scenario.TargetZ;
		S.PositionError = std::sqrt(Dx * Dx + Dz * Dz);
		S.BaseAltitude = K.Base.Y;
		S.bCrashed = bCrashed;
		return S;
	}

	EOutcome FFlightSession::Step(bool bAutopilot, const FControl& ManualControl)
	{
		if (Outcome != EOutcome::Flying) { return Outcome; }
		std::string NewPhase = "manual";
		FControl Cmd = Pilot.Act(State, NewPhase); // always run so guidance state stays warm for hand-back
		if (!bAutopilot) { Cmd = ManualControl; NewPhase = "manual"; }
		Phase = NewPhase;
		State = StepVehicle(State, Cmd, GetBody(Scenario.BodyId), Scenario.Vehicle, FixedDt, &LastStep);
		Time += FixedDt;

		if (Scenario.MissionMode == EMissionMode::BoosterFullFlight)
		{
			// Hold-down clamps react net thrust during pre-liftoff ignition (0..2.0 s), releasing at T+00:02.
			if (!PadState.bClampReleased)
			{
				if (Time + 1e-9 < 2.0)
				{
					State.P = Scenario.Initial.P;
					State.V = { 0.0, 0.0, 0.0 };
					State.Q = Scenario.Initial.Q;
					State.W = { 0.0, 0.0, 0.0 };
				}
				else
				{
					PadState.bClampReleased = true;
					PadState.ClampReleaseTimeS = Time;
					PadState.QdSwingTimeS = Time;
				}
			}
			if (PadState.bClampReleased && PadState.QdSwingTimeS >= 0.0)
			{
				const double SwingFrac = Clamp((Time - PadState.QdSwingTimeS) / 3.0, 0.0, 1.0);
				PadState.QdSwingAngleDeg = 75.0 * SwingFrac;
				PadState.bQdSwungAway = PadState.QdSwingAngleDeg >= 45.0;
			}
		}

		const FKinematics K = ComputeKinematics(State, Scenario.Vehicle.Height);
		if (!bArmedForLanding && K.Base.Y > Scenario.TargetBaseAlt + 100.0 && State.V.Y < 0.0)
		{
			bArmedForLanding = true;
		}
		if (bArmedForLanding)
		{
			if (Scenario.bCatch)
			{
				const FLandingSample Preview = Sample(false);
				const FLandingScore Scored = ScoreLanding(Preview, Scenario.Tolerances);
				Hold = Scored.bSuccess ? Hold + FixedDt : 0;
				if (Hold >= 0.45) { Score = Scored; Outcome = EOutcome::Catch; }
				else if (K.Base.Y < Scenario.TargetBaseAlt - 25)
				{
					Score = ScoreLanding(Sample(true), Scenario.Tolerances);
					Outcome = EOutcome::MissedChopsticks;
				}
			}
			else if (K.Base.Y <= 0.15 && K.BaseVel.Y <= 0.6)
			{
				const bool bCrashed = K.BaseVel.Y < -HardImpactSpeed;
				FLandingSample S = Sample(bCrashed);
				S.BaseAltitude = std::max(0.0, S.BaseAltitude);
				Score = ScoreLanding(S, Scenario.Tolerances);
				Outcome = bCrashed ? EOutcome::HardImpact : EOutcome::Touchdown;
			}
		}
		if (Scenario.MissionMode == EMissionMode::BoosterFullFlight)
		{
			const double DxPad = K.Base.X - Scenario.TargetX;
			const double DzPad = K.Base.Z - Scenario.TargetZ;
			const double DistPad = std::sqrt(DxPad * DxPad + DzPad * DzPad);
			const bool bNearPadLow = DistPad <= 150.0 && K.Base.Y < 180.0;
			if (bNearPadLow && (!PadState.bClampReleased || LastStep.Engines > 0))
			{
				PadState.bDelugeActive = true;
				const double Prox = Clamp(1.0 - K.Base.Y / 180.0, 0.0, 1.0);
				PadState.DelugeIntensity = !PadState.bClampReleased ? 1.0 : Clamp(0.35 + 0.65 * Prox, 0.0, 1.0);
			}
			else
			{
				PadState.bDelugeActive = false;
				PadState.DelugeIntensity = 0.0;
			}
			if (Scenario.bCatch && bArmedForLanding)
			{
				const double HAboveCatch = std::max(0.0, K.Base.Y - Scenario.TargetBaseAlt);
				if (Outcome == EOutcome::Catch)
				{
					PadState.ChopstickArmClosure = 1.0;
					PadState.bArmsClosed = true;
					PadState.CatchTimeS = Time;
				}
				else if (HAboveCatch < 45.0)
				{
					PadState.ChopstickArmClosure = Clamp((45.0 - HAboveCatch) / 45.0, 0.0, 0.92);
				}
			}
		}
		if ((Scenario.MissionMode == EMissionMode::ShipFullFlight || Scenario.MissionMode == EMissionMode::BoosterFullFlight) &&
			(Outcome == EOutcome::Touchdown || Outcome == EOutcome::Catch))
		{
			// Engine cutoff on completed full-flight touchdown/catch so plumes and telemetry report 0 engines.
			LastStep.Thrust = 0.0;
			LastStep.Engines = 0;
			LastStep.Throttle = 0.0;
			LastStep.EngineBitmask = 0ULL;
		}
		return Outcome;
	}

	FRunResult RunAutopilot(const FScenario& Scenario, double MaxTime)
	{
		FFlightSession Session(Scenario);
		const FControl None;
		const double EffectiveMaxTime = (Scenario.MissionMode == EMissionMode::BoosterFullFlight && MaxTime < 460.0) ? 460.0 : MaxTime;
		while (Session.GetTime() < EffectiveMaxTime)
		{
			if (Session.Step(true, None) != EOutcome::Flying)
			{
				return { Session.GetOutcome(), Session.GetScore(), Session.GetTime() };
			}
		}
		return { EOutcome::TimedOut, ScoreLanding(Session.Sample(false), Scenario.Tolerances), Session.GetTime() };
	}

	// ----------------------------------------- Telemetry & Per-Engine Bitmask
	static std::vector<FEngineSlot> BuildBoosterLayout()
	{
		// game assumption: 33-engine Super Heavy layout (3 center + 10 middle + 20 outer)
		std::vector<FEngineSlot> Slots;
		Slots.reserve(33);
		for (int K = 0; K < 3; ++K)
		{
			const double Ang = Rad(90.0 + 120.0 * K);
			Slots.push_back({ K, EEngineRing::Center, 0.19 * std::cos(Ang), 0.19 * std::sin(Ang), 0.095, true });
		}
		for (int K = 0; K < 10; ++K)
		{
			const double Ang = Rad(18.0 + 36.0 * K);
			Slots.push_back({ 3 + K, EEngineRing::Middle, 0.48 * std::cos(Ang), 0.48 * std::sin(Ang), 0.095, true });
		}
		for (int K = 0; K < 20; ++K)
		{
			const double Ang = Rad(9.0 + 18.0 * K);
			Slots.push_back({ 13 + K, EEngineRing::Outer, 0.81 * std::cos(Ang), 0.81 * std::sin(Ang), 0.090, false });
		}
		return Slots;
	}

	static std::vector<FEngineSlot> BuildShipLayout()
	{
		// game assumption: 6-engine Starship layout (3 sea-level center + 3 vacuum outer)
		std::vector<FEngineSlot> Slots;
		Slots.reserve(6);
		for (int K = 0; K < 3; ++K)
		{
			const double Ang = Rad(90.0 + 120.0 * K);
			Slots.push_back({ K, EEngineRing::SeaLevelCenter, 0.24 * std::cos(Ang), 0.24 * std::sin(Ang), 0.135, true });
		}
		for (int K = 0; K < 3; ++K)
		{
			const double Ang = Rad(30.0 + 120.0 * K);
			Slots.push_back({ 3 + K, EEngineRing::VacuumOuter, 0.62 * std::cos(Ang), 0.62 * std::sin(Ang), 0.220, false });
		}
		return Slots;
	}

	const std::vector<FEngineSlot>& GetEngineLayout(EVehicle Vehicle)
	{
		static const std::vector<FEngineSlot> ShipLayout = BuildShipLayout();
		static const std::vector<FEngineSlot> BoosterLayout = BuildBoosterLayout();
		return Vehicle == EVehicle::Booster ? BoosterLayout : ShipLayout;
	}

	int PopCount64(uint64_t Mask)
	{
		int Count = 0;
		while (Mask != 0ULL)
		{
			Mask &= (Mask - 1ULL);
			++Count;
		}
		return Count;
	}

	uint64_t ComputeEngineBitmask(EVehicle Vehicle, int FiringEngines, double Throttle)
	{
		if (FiringEngines <= 0 || Throttle <= 0.0) { return 0ULL; }
		// game assumption: symmetric inner-to-outer firing order per ring
		static constexpr int BoosterOrder[33] = {
			// Center ring (0..2)
			0, 1, 2,
			// Middle ring (3..12), opposite pairs for balanced partial burns
			3, 8, 5, 10, 4, 9, 6, 11, 7, 12,
			// Outer ring (13..32), opposite pairs for balanced partial burns
			13, 23, 18, 28, 15, 25, 20, 30, 14, 24, 19, 29, 16, 26, 21, 31, 17, 27, 22, 32
		};
		static constexpr int ShipOrder[6] = { 0, 1, 2, 3, 4, 5 };

		const int MaxCount = Vehicle == EVehicle::Booster ? 33 : 6;
		const int Clamped = std::max(0, std::min(MaxCount, FiringEngines));
		const int* Order = Vehicle == EVehicle::Booster ? BoosterOrder : ShipOrder;
		uint64_t Mask = 0ULL;
		for (int I = 0; I < Clamped; ++I)
		{
			Mask |= (1ULL << static_cast<uint64_t>(Order[I]));
		}
		return Mask;
	}

	double EngineBrightness(uint64_t EngineBitmask, int EngineIndex, double Throttle)
	{
		if (EngineIndex < 0 || EngineIndex >= 64 || Throttle <= 0.0) { return 0.0; }
		if (((EngineBitmask >> static_cast<uint64_t>(EngineIndex)) & 1ULL) == 0ULL) { return 0.0; }
		// game assumption: lit icon brightness scales linearly from 0.25 at 0% to 1.00 at 100% throttle.
		return 0.25 + 0.75 * Clamp(Throttle, 0.0, 1.0);
	}

	static std::string FormatMissionTime(double Seconds)
	{
		const double Clamped = std::max(0.0, Seconds);
		const int TotalTenths = static_cast<int>(std::llround(Clamped * 10.0));
		const int Mins = TotalTenths / 600;
		const int Secs = (TotalTenths / 10) % 60;
		const int Tenths = TotalTenths % 10;
		char Buf[32];
		std::snprintf(Buf, sizeof(Buf), "T+%02d:%02d.%d", Mins, Secs, Tenths);
		return std::string(Buf);
	}

	static std::string UpperPhase(const std::string& Raw)
	{
		std::string Out;
		Out.reserve(Raw.size());
		for (char Ch : Raw)
		{
			Out.push_back(static_cast<char>(std::toupper(static_cast<unsigned char>(Ch))));
		}
		return Out;
	}

	FTelemetrySnapshot BuildTelemetrySnapshot(const FFlightSession& Session, bool bAutopilot)
	{
		const FScenario& Sc = Session.GetScenario();
		const FState& St = Session.GetState();
		const FKinematics K = ComputeKinematics(St, Sc.Vehicle.Height);
		const FStepInfo& Step = Session.GetLastStep();
		const EOutcome Out = Session.GetOutcome();
		const bool bFlying = Out == EOutcome::Flying;

		FTelemetrySnapshot Snap;
		Snap.VehicleId = Sc.VehicleId;
		Snap.Outcome = Out;
		Snap.bAutopilot = bAutopilot;

		Snap.MissionTimeS = Session.GetTime();
		Snap.SpeedMs = Length(K.BaseVel);
		Snap.AltitudeM = K.Base.Y;
		Snap.VerticalSpeedMs = K.BaseVel.Y;
		Snap.HorizontalSpeedMs = std::sqrt(K.BaseVel.X * K.BaseVel.X + K.BaseVel.Z * K.BaseVel.Z);
		Snap.PropellantKg = std::max(0.0, St.Propellant);
		Snap.PropellantTonnes = Snap.PropellantKg / 1000.0;
		Snap.PropellantPct = Sc.Vehicle.PropellantCapacity > 0.0
			? Clamp(100.0 * Snap.PropellantKg / Sc.Vehicle.PropellantCapacity, 0.0, 100.0)
			: 0.0;

		Snap.TotalEngines = Sc.Vehicle.EngineCount;
		Snap.Throttle = (bFlying && Step.Engines > 0) ? Clamp(Step.Throttle, 0.0, 1.0) : 0.0;
		Snap.ThrottlePct = Snap.Throttle * 100.0;
		Snap.EngineBitmask = bFlying ? Step.EngineBitmask : 0ULL;
		Snap.FiringEngines = PopCount64(Snap.EngineBitmask);
		Snap.Phase = bFlying ? Session.GetPhase() : std::string(OutcomeName(Out));

		char Buf[64];
		Snap.MissionTimeText = FormatMissionTime(Snap.MissionTimeS);
		std::snprintf(Buf, sizeof(Buf), "%.1f m/s", Snap.SpeedMs);
		Snap.SpeedText = Buf;
		std::snprintf(Buf, sizeof(Buf), "%.1f m", Snap.AltitudeM);
		Snap.AltitudeText = Buf;
		std::snprintf(Buf, sizeof(Buf), "%+.1f m/s", Snap.VerticalSpeedMs);
		Snap.VerticalSpeedText = Buf;
		std::snprintf(Buf, sizeof(Buf), "%.1f m/s", Snap.HorizontalSpeedMs);
		Snap.HorizontalSpeedText = Buf;
		std::snprintf(Buf, sizeof(Buf), "%.1f t (%.1f%%)", Snap.PropellantTonnes, Snap.PropellantPct);
		Snap.PropellantText = Buf;
		std::snprintf(Buf, sizeof(Buf), "%.0f%%", Snap.ThrottlePct);
		Snap.ThrottleText = Buf;
		Snap.PhaseText = UpperPhase(Snap.Phase);
		std::snprintf(Buf, sizeof(Buf), "%d / %d", Snap.FiringEngines, Snap.TotalEngines);
		Snap.EngineCountText = Buf;

		return Snap;
	}

	// ----------------------------------------- Per-Engine Raptor Plumes (#26)
	double AmbientPressureRatio(const FBodyConstants& Body, double AltitudeM)
	{
		if (!Body.bAtmosphere || GBodies[0].Rho0 <= 0.0) { return 0.0; }
		const double Alt = std::max(0.0, AltitudeM);
		return Clamp(AtmosphericDensity(Body, Alt) / GBodies[0].Rho0, 0.0, 1.0);
	}

	static FPlumeColor LerpColor(const FPlumeColor& A, const FPlumeColor& B, double T)
	{
		const double U = Clamp(T, 0.0, 1.0);
		return { A.R + (B.R - A.R) * U, A.G + (B.G - A.G) * U, A.B + (B.B - A.B) * U };
	}

	FPlumeFrame BuildPlumeFrame(EVehicle Vehicle, EBody BodyId, uint64_t EngineBitmask, double Throttle, double AltitudeM)
	{
		const FVehicleConstants& V = GetVehicle(Vehicle);
		const FBodyConstants& Body = GetBody(BodyId);
		const std::vector<FEngineSlot>& Layout = GetEngineLayout(Vehicle);
		const double ClampedThrottle = Clamp(Throttle, 0.0, 1.0);
		const double PressRatio = AmbientPressureRatio(Body, AltitudeM);
		const double VacFactor = 1.0 - std::pow(PressRatio, 0.35);
		const double VehicleRadiusM = V.Diameter * 0.5;

		// Grounded in SpaceX Flight 13/14 sea-level, altitude (a0 1840s) and near-vacuum (a0 1865s) reference frames:
		//   Sea-level methalox outer plume: blue-violet ~258 deg (RGB 0.62, 0.55, 0.78)
		//   Near-vacuum methalox SL outer:  blue-violet ~226 deg (RGB 0.42, 0.51, 0.82)
		//   Near-vacuum RVac outer:         wider cooler blue-violet ~218 deg (RGB 0.40, 0.49, 0.64)
		const FPlumeColor SlOuterSL = { 0.62, 0.55, 0.78 };
		const FPlumeColor SlOuterVac = { 0.42, 0.51, 0.82 };
		const FPlumeColor RvacOuterSL = { 0.54, 0.52, 0.74 };
		const FPlumeColor RvacOuterVac = { 0.40, 0.49, 0.64 };
		const FPlumeColor CoreSL = { 0.94, 0.88, 1.00 };
		const FPlumeColor CoreVac = { 0.76, 0.82, 1.00 };

		// Nozzle exit diameters: Raptor sea-level ~1.3 m, Raptor Vacuum (RVac) ~2.3 m.
		constexpr double SlNozzleDiamM = 1.30;
		constexpr double RvacNozzleDiamM = 2.30;

		FPlumeFrame Frame;
		Frame.VehicleId = Vehicle;
		Frame.EngineBitmask = ClampedThrottle > 0.0 ? EngineBitmask : 0ULL;
		Frame.Throttle = ClampedThrottle;
		Frame.AltitudeM = AltitudeM;
		Frame.AmbientPressureRatio = PressRatio;
		Frame.TotalEngines = static_cast<int>(Layout.size());
		Frame.Engines.reserve(Layout.size());

		double MaxActiveLenM = 0.0;
		double MaxActiveRadialExtentM = 0.0;
		double MaxSinglePlumeDiamM = 0.0;

		for (const FEngineSlot& Slot : Layout)
		{
			FEnginePlumeState P;
			P.EngineIndex = Slot.Index;
			P.Ring = Slot.Ring;
			P.bVacuumNozzle = (Slot.Ring == EEngineRing::VacuumOuter);
			P.SocketX = Slot.XNorm * VehicleRadiusM;
			P.SocketZ = Slot.YNorm * VehicleRadiusM;
			P.NozzleExitDiameterM = P.bVacuumNozzle ? RvacNozzleDiamM : SlNozzleDiamM;
			P.AmbientPressureRatio = PressRatio;

			const bool bLit = EngineBrightness(Frame.EngineBitmask, Slot.Index, ClampedThrottle) > 0.0;
			P.bActive = bLit;

			// Plume expansion with falling ambient pressure; RVac expands wider than SL at every altitude.
			P.ExpansionRatio = P.bVacuumNozzle
				? (1.25 + 2.55 * VacFactor)
				: (1.00 + 1.85 * VacFactor);

			P.CoreColor = LerpColor(CoreSL, CoreVac, VacFactor);
			P.OuterColor = P.bVacuumNozzle
				? LerpColor(RvacOuterSL, RvacOuterVac, VacFactor)
				: LerpColor(SlOuterSL, SlOuterVac, VacFactor);

			if (bLit)
			{
				++Frame.ActivePlumes;
				if (P.bVacuumNozzle) { ++Frame.VacuumActive; }
				else { ++Frame.SeaLevelActive; }

				const double ThrottleLenScale = 0.25 + 0.75 * ClampedThrottle;
				const double BaseLD = P.bVacuumNozzle ? 14.5 : 15.0;
				const double AltLenGrow = 1.0 + 0.65 * VacFactor;

				P.PlumeDiameterM = P.NozzleExitDiameterM * P.ExpansionRatio;
				P.PlumeLengthM = P.NozzleExitDiameterM * BaseLD * ThrottleLenScale * AltLenGrow;
				P.LengthToDiameter = P.PlumeDiameterM > 1e-6 ? (P.PlumeLengthM / P.PlumeDiameterM) : 0.0;
				P.Intensity = EngineBrightness(Frame.EngineBitmask, Slot.Index, ClampedThrottle)
					* (P.bVacuumNozzle ? 0.85 : 1.0);

				// Sea-level Mach shock diamonds: strong at sea level (P ~ 1), fade monotonically with altitude, 0 in vacuum.
				if (!P.bVacuumNozzle && PressRatio > 0.08)
				{
					P.ShockDiamondContrast = Clamp(0.88 * std::pow(PressRatio, 0.55) * (0.45 + 0.55 * ClampedThrottle), 0.0, 1.0);
					P.ShockDiamondCount = std::max(1, std::min(6, static_cast<int>(std::lround(5.0 * std::pow(PressRatio, 0.35)))));
					P.ShockDiamondSpacingM = P.NozzleExitDiameterM * (1.15 + 0.55 * ClampedThrottle) * (1.0 + 0.40 * (1.0 - PressRatio));
				}
				else if (P.bVacuumNozzle && PressRatio > 0.20)
				{
					// Overexpanded RVac at sea level has weak, damped internal shock structure.
					P.ShockDiamondContrast = Clamp(0.22 * std::pow(PressRatio, 0.70) * ClampedThrottle, 0.0, 1.0);
					P.ShockDiamondCount = 2;
					P.ShockDiamondSpacingM = P.NozzleExitDiameterM * (0.95 + 0.35 * ClampedThrottle);
				}

				MaxActiveLenM = std::max(MaxActiveLenM, P.PlumeLengthM);
				MaxSinglePlumeDiamM = std::max(MaxSinglePlumeDiamM, P.PlumeDiameterM);
				const double RadialM = std::sqrt(P.SocketX * P.SocketX + P.SocketZ * P.SocketZ) + 0.5 * P.PlumeDiameterM;
				MaxActiveRadialExtentM = std::max(MaxActiveRadialExtentM, RadialM);
			}

			Frame.Engines.push_back(P);
		}

		if (Frame.ActivePlumes > 0)
		{
			const double CoalesceScale = 1.0 + 1.15 * std::log2(static_cast<double>(Frame.ActivePlumes));
			Frame.ClusterLengthM = MaxActiveLenM * CoalesceScale;
			Frame.ClusterDiameterM = std::max(MaxSinglePlumeDiamM, 2.0 * MaxActiveRadialExtentM);
			Frame.ClusterLengthToDiameter = Frame.ClusterDiameterM > 1e-6
				? (Frame.ClusterLengthM / Frame.ClusterDiameterM)
				: 0.0;
		}

		return Frame;
	}

	FPlumeFrame BuildPlumeFrameFromSession(const FFlightSession& Session)
	{
		const FScenario& Sc = Session.GetScenario();
		const FState& St = Session.GetState();
		const FKinematics K = ComputeKinematics(St, Sc.Vehicle.Height);
		const FStepInfo& Step = Session.GetLastStep();
		const bool bFlying = Session.GetOutcome() == EOutcome::Flying;
		const uint64_t Mask = bFlying ? Step.EngineBitmask : 0ULL;
		const double Thr = (bFlying && Step.Engines > 0) ? Step.Throttle : 0.0;
		return BuildPlumeFrame(Sc.VehicleId, Sc.BodyId, Mask, Thr, K.Base.Y);
	}
}
