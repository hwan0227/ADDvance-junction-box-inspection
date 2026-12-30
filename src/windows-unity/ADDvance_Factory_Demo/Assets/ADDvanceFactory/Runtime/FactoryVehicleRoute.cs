using UnityEngine;

namespace ADDvance
{
    public sealed partial class FactoryVehicleFit
    {
        enum RouteStage { Ready, Approach, Inspect, Release, Routed, Hold }

        static readonly Vector3 Entry = new Vector3(0, 0, 3.2f);
        static readonly Vector3 ExitFork = new Vector3(0, 0, -4.25f);
        static readonly Vector3 OkExit = new Vector3(0, 0, -10.65f);
        static readonly Vector3 NgExit = new Vector3(-4.2f, 0, -10.65f);
        Transform vehicle, driverDoor;
        RouteStage routeStage;
        float releaseTime;
        bool routeToNg;
        internal int VehiclesOk { get; private set; }
        internal int VehiclesNg { get; private set; }
        internal bool Paused { get; private set; }
        internal Vector3 CameraOffset => vehicle ? transform.TransformVector(vehicle.localPosition) : Vector3.zero;
        internal bool ShowingRoute => routeStage == RouteStage.Release || routeStage == RouteStage.Routed;
        internal bool CanChooseCondition => routeStage == RouteStage.Ready || routeStage == RouteStage.Routed || routeStage == RouteStage.Hold;
        internal bool CanRescan => routeStage == RouteStage.Hold;
        internal string RouteMessage
        {
            get
            {
                switch (routeStage)
                {
                    case RouteStage.Approach: return "VEHICLE APPROACHING CAM 01";
                    case RouteStage.Inspect: return "CAPTURING AT STOP";
                    case RouteStage.Release: return routeToNg ? "ROUTING TO NG REWORK" : "ROUTING TO OK EXIT";
                    case RouteStage.Routed: return routeToNg ? "ARRIVED AT NG REWORK" : "ARRIVED AT OK EXIT";
                    case RouteStage.Hold: return "HELD AT STATION / REVIEW";
                    default: return "READY / PRESS START";
                }
            }
        }

        internal void StartRoute()
        {
            Paused = false;
            if (routeStage == RouteStage.Hold)
            {
                routeStage = RouteStage.Inspect;
                RequestScan();
            }
            else if (routeStage == RouteStage.Ready || routeStage == RouteStage.Routed)
            {
                PrepareVehicle();
                routeStage = RouteStage.Approach;
            }
        }

        internal void TogglePause() => Paused = !Paused;

        internal void ResetRoute()
        {
            VehiclesOk = VehiclesNg = 0;
            Paused = false;
            PrepareVehicle();
        }

        void PrepareVehicle()
        {
            if (pending != null)
            {
                StopCoroutine(pending);
                pending = null;
            }
            routeStage = RouteStage.Ready;
            vehicle.localPosition = Entry;
            vehicle.localRotation = Quaternion.identity;
            driverDoor.localRotation = Quaternion.identity;
            HasResult = false;
            releaseTime = 0;
            if (feed && feed.IsCreated())
            {
                RenderTexture previous = RenderTexture.active;
                RenderTexture.active = feed;
                GL.Clear(true, true, new Color(.04f,.055f,.07f));
                RenderTexture.active = previous;
            }
        }

        void Update()
        {
            if (Paused) return;
            float dt = Time.deltaTime;
            switch (routeStage)
            {
                case RouteStage.Approach:
                    vehicle.localPosition = Vector3.MoveTowards(vehicle.localPosition, Vector3.zero, 1.9f * dt);
                    if (vehicle.localPosition != Vector3.zero) return;
                    driverDoor.localRotation = Quaternion.Euler(0, 114, 0);
                    routeStage = RouteStage.Inspect;
                    RequestScan();
                    break;
                case RouteStage.Inspect:
                    if (!HasResult) return;
                    if (Result == FactoryFitVision.Verdict.Review)
                    {
                        routeStage = RouteStage.Hold;
                        return;
                    }
                    routeToNg = Result == FactoryFitVision.Verdict.Fail;
                    routeStage = RouteStage.Release;
                    break;
                case RouteStage.Release:
                    releaseTime += dt;
                    if (releaseTime < 1.25f) return;
                    driverDoor.localRotation = Quaternion.RotateTowards(driverDoor.localRotation, Quaternion.identity, dt * 170);
                    if (driverDoor.localRotation != Quaternion.identity) return;
                    DriveToLane(dt * 2.8f);
                    break;
            }
        }

        void DriveToLane(float step)
        {
            Vector3 current = vehicle.localPosition;
            Vector3 goal = routeToNg ? NgExit : OkExit;
            if (routeToNg && current.z > ExitFork.z)
            {
                vehicle.localPosition = Vector3.MoveTowards(current, ExitFork, step);
                return;
            }
            vehicle.localPosition = Vector3.MoveTowards(current, goal, step);
            Vector3 direction = goal - current;
            if (direction.sqrMagnitude > .0001f)
            {
                var facing = Quaternion.LookRotation(-direction.normalized, Vector3.up);
                vehicle.localRotation = Quaternion.RotateTowards(vehicle.localRotation, facing, step * 40);
            }
            if (vehicle.localPosition != goal) return;
            routeStage = RouteStage.Routed;
            if (routeToNg) VehiclesNg++;
            else VehiclesOk++;
        }

        void RouteFloor(Material neutral, Material ok, Material ng, Material lettering)
        {
            Lane("Inspection approach", Entry + new Vector3(0, 0, 2.1f), ExitFork, neutral, lettering);
            Lane("OK exit", ExitFork, OkExit - new Vector3(0,0,1), ok, lettering);
            Lane("NG rework", ExitFork, NgExit - new Vector3(0,0,1), ng, lettering);
            Sign("OK EXIT", OkExit + new Vector3(0, .035f, 1.5f));
            Sign("NG REWORK", NgExit + new Vector3(0, .035f, 1.5f));
        }

        void Lane(string name, Vector3 start, Vector3 end, Material surface, Material edge)
        {
            Vector3 center = (start + end) * .5f;
            center.y = .015f;
            float length = Vector3.Distance(start, end);
            var lane = Group(name);
            lane.localPosition = center;
            lane.localRotation = Quaternion.LookRotation(end - start);
            Part("Drive lane", Vector3.zero, new Vector3(2.85f,.025f,length), surface,lane);
            foreach (int side in new[] {-1,1})
                Part("Edge marking",new Vector3(side*1.34f,.017f,0),new Vector3(.07f,.008f,length),edge,lane);
        }

        void Sign(string value, Vector3 point)
        {
            var sign = Group(value);
            sign.localPosition = point;
            sign.localRotation = Quaternion.Euler(90,0,180);
            var text = sign.gameObject.AddComponent<TextMesh>();
            text.text = value;
            text.characterSize = .042f;
            text.fontSize = 96;
            text.anchor = TextAnchor.MiddleCenter;
            text.color = Color.white;
        }
    }
}
