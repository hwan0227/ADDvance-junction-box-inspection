using System.Collections;
using System.Collections.Generic;
using UnityEngine;

namespace ADDvance
{
    public sealed partial class FactoryVehicleFit : MonoBehaviour
    {
        internal const int View = 10;
        internal const int ImageWidth = 640;
        internal const int ImageHeight = 432;
        static readonly Vector3 Bay = new Vector3(19, 0, -38.5f);
        internal static readonly Vector3 Eye = Bay + new Vector3(3.75f, 1.94f, -2.90f);
        internal static readonly Vector3 Target = Bay + new Vector3(.30f, .76f, -.21f);
        internal static readonly string[] CaseLabels = { "NORMAL", "BOX LIFTED", "PLUG BACKED OUT", "LATCH OPEN", "OCCLUDED" };
        internal static readonly string[] CheckLabels = { "JB MOUNT", "CONN 01", "CONN 02", "CONN 03", "CONN 04" };
        static readonly Vector3 CameraEye = new Vector3(1.76f, 1.22f, -.20f);
        static readonly Vector3 CameraTarget = new Vector3(.69f, .72f, -.53f);
        static readonly Vector3[] ReferenceMounts =
        {
            new Vector3(.704f, .934f, -.87f), new Vector3(.704f, .934f, -.27f)
        };
        static readonly Vector3 ReferenceModule = new Vector3(.735f, .892f, -.57f);
        static readonly float[] PortZ = { -.795f, -.645f, -.495f, -.345f };
        readonly List<Material> paint = new List<Material>();
        readonly Transform[] connectors = new Transform[4];
        readonly Transform[] locks = new Transform[4];
        readonly FactoryFitVision.Verdict[] checks = new FactoryFitVision.Verdict[5];
        readonly FactoryFitVision.Mark[] overlays = new FactoryFitVision.Mark[5];
        Transform housing;
        GameObject shield;
        Camera inspectionCamera;
        RenderTexture feed;
        Texture2D frame;
        Coroutine pending;

        internal int CurrentCase { get; private set; }
        internal bool HasResult { get; private set; }
        internal FactoryFitVision.Verdict Result { get; private set; }
        internal RenderTexture Feed => feed;
        internal FactoryFitVision.Verdict Check(int index) => checks[index];
        internal FactoryFitVision.Mark Overlay(int index) => overlays[index];

        internal static FactoryVehicleFit Create(Transform factory)
        {
            var obj = new GameObject("Vehicle fit | open driver door");
            obj.transform.SetParent(factory, false);
            obj.transform.localPosition = Bay;
            var fit = obj.AddComponent<FactoryVehicleFit>();
            fit.vehicle = fit.Group("Complete vehicle with installed junction box");
            fit.Build();
            fit.SetupCamera();
            fit.SelectCase(0);
            fit.ResetRoute();
            return fit;
        }

        static Vector3 PlugReference(int index) => new Vector3(.800f, .661f, PortZ[index]);
        static Vector3 LockReference(int index) => new Vector3(.776f, .754f, PortZ[index] + .033f);

        internal void SelectCase(int index)
        {
            if (!CanChooseCondition) return;
            PrepareVehicle();
            CurrentCase = Mathf.Clamp(index, 0, CaseLabels.Length - 1);
            housing.localPosition = CurrentCase == 1 ? new Vector3(.01f, .062f, 0) : Vector3.zero;
            for (int i = 0; i < PortZ.Length; i++)
            {
                Vector3 plugOffset = CurrentCase == 2 && i == 1 ? new Vector3(.078f, -.014f, 0) : Vector3.zero;
                Vector3 lockOffset = CurrentCase == 3 && i == 2 ? new Vector3(.014f, .046f, .020f) : Vector3.zero;
                connectors[i].localPosition = PlugReference(i) + plugOffset;
                locks[i].localPosition = LockReference(i) + plugOffset + lockOffset;
            }
            shield.SetActive(CurrentCase == 4);
        }

        void SetupCamera()
        {
            feed = new RenderTexture(ImageWidth, ImageHeight, 24, RenderTextureFormat.ARGB32)
                { name = "CAM 01 | in-vehicle EOL crop" };
            frame = new Texture2D(ImageWidth, ImageHeight, TextureFormat.RGBA32, false);
            var fixture = Group("CAM 01 | door-side inspection camera");
            fixture.localPosition = CameraEye;
            fixture.localRotation = Quaternion.LookRotation(CameraTarget - CameraEye);
            inspectionCamera = fixture.gameObject.AddComponent<Camera>();
            inspectionCamera.enabled = false;
            inspectionCamera.fieldOfView = 35;
            inspectionCamera.nearClipPlane = .12f;
            inspectionCamera.farClipPlane = 5f;
            inspectionCamera.clearFlags = CameraClearFlags.SolidColor;
            inspectionCamera.backgroundColor = new Color(.04f, .055f, .07f);
            inspectionCamera.allowHDR = false;
            inspectionCamera.allowMSAA = false;
            inspectionCamera.targetTexture = feed;
            inspectionCamera.aspect = (float)ImageWidth / ImageHeight;
        }

        internal void RequestScan()
        {
            if (pending != null) StopCoroutine(pending);
            HasResult = false;
            pending = StartCoroutine(CaptureAfterFrame());
        }

        IEnumerator CaptureAfterFrame()
        {
            yield return null;
            yield return new WaitForEndOfFrame();
            inspectionCamera.Render();
            RenderTexture previous = RenderTexture.active;
            try
            {
                RenderTexture.active = feed;
                frame.ReadPixels(new Rect(0, 0, ImageWidth, ImageHeight), 0, 0, false);
                Evaluate(frame.GetPixels32());
            }
            finally
            {
                RenderTexture.active = previous;
                pending = null;
            }
        }

        Vector2 Pixel(Vector3 bayPoint)
        {
            Vector3 p = inspectionCamera.WorldToViewportPoint(transform.TransformPoint(bayPoint));
            return new Vector2(p.x * ImageWidth, p.y * ImageHeight);
        }

        FactoryFitVision.Mark Read(Color32[] pixels, Vector2 at, int radius, FactoryFitVision.Paint color)
        {
            return FactoryFitVision.Find(pixels, ImageWidth, ImageHeight, at, radius, color);
        }

        void Evaluate(Color32[] pixels)
        {
            Vector2 a = Pixel(ReferenceMounts[0]), b = Pixel(ReferenceMounts[1]);
            var left = Read(pixels, a, 25, FactoryFitVision.Paint.Orange);
            var right = Read(pixels, b, 25, FactoryFitVision.Paint.Orange);
            System.Array.Clear(overlays, 0, overlays.Length);
            if (!left.Visible || !right.Visible)
            {
                for (int i = 0; i < checks.Length; i++) checks[i] = FactoryFitVision.Verdict.Review;
                Result = FactoryFitVision.Verdict.Review;
                HasResult = true;
                return;
            }
            // The fixture marks anchor the camera recipe. Simulation cases are never read here.
            Vector2 correction = ((left.Center - a) + (right.Center - b)) / 2f;
            Vector2 expectedModule = Pixel(ReferenceModule) + correction;
            overlays[0] = Read(pixels, expectedModule, 49, FactoryFitVision.Paint.Green);
            checks[0] = FactoryFitVision.Compare(overlays[0], expectedModule, 10);
            // Connector seating is measured relative to the box. A displaced mount
            // should not by itself report all four connectors as disconnected.
            Vector2 boxOffset = overlays[0].Visible ? overlays[0].Center - expectedModule : Vector2.zero;
            for (int i = 0; i < PortZ.Length; i++)
            {
                Vector2 plug = Pixel(PlugReference(i)) + correction + boxOffset;
                Vector2 marker = Pixel(LockReference(i)) + correction + boxOffset;
                var plugMark = Read(pixels, plug, 42, FactoryFitVision.Paint.Pink);
                var latchMark = Read(pixels, marker, 42, FactoryFitVision.Paint.Cyan);
                overlays[i + 1] = plugMark.Visible ? plugMark : latchMark;
                var plugResult = FactoryFitVision.Compare(plugMark, plug, 9);
                var latchResult = FactoryFitVision.Compare(latchMark, marker, 9);
                checks[i + 1] = overlays[0].Visible ? Merge(plugResult, latchResult) : FactoryFitVision.Verdict.Review;
            }
            Result = FactoryFitVision.Verdict.Pass;
            foreach (var check in checks) Result = Merge(Result, check);
            HasResult = true;
        }

        static FactoryFitVision.Verdict Merge(FactoryFitVision.Verdict a, FactoryFitVision.Verdict b)
        {
            if (a == FactoryFitVision.Verdict.Fail || b == FactoryFitVision.Verdict.Fail) return FactoryFitVision.Verdict.Fail;
            if (a == FactoryFitVision.Verdict.Review || b == FactoryFitVision.Verdict.Review) return FactoryFitVision.Verdict.Review;
            return FactoryFitVision.Verdict.Pass;
        }

        Material MaterialFor(string name, Color color, bool witness = false)
        {
            var shader = Shader.Find(witness ? "Universal Render Pipeline/Unlit" : "Universal Render Pipeline/Lit");
            if (!shader) shader = Shader.Find(witness ? "Unlit/Color" : "Standard");
            var material = new Material(shader) { name = name, color = color };
            if (material.HasProperty("_Smoothness")) material.SetFloat("_Smoothness", .38f);
            paint.Add(material);
            return material;
        }

        Transform Group(string name, Transform parent = null)
        {
            var obj = new GameObject(name);
            obj.transform.SetParent(parent ? parent : transform, false);
            return obj.transform;
        }

        Transform Part(string name, Vector3 position, Vector3 dimensions, Material material,
            Transform parent = null, PrimitiveType shape = PrimitiveType.Cube)
        {
            var obj = GameObject.CreatePrimitive(shape);
            obj.name = name;
            var collider = obj.GetComponent<Collider>();
            collider.enabled = false;
            Destroy(collider);
            obj.transform.SetParent(parent ? parent : vehicle, false);
            obj.transform.localPosition = position;
            obj.transform.localScale = dimensions;
            obj.GetComponent<MeshRenderer>().sharedMaterial = material;
            return obj.transform;
        }

        void Build()
        {
            var shell = MaterialFor("Pearl body", new Color(.77f,.82f,.85f));
            var trim = MaterialFor("Cabin graphite", new Color(.103f,.119f,.133f));
            var rubber = MaterialFor("Black tyre", new Color(.035f,.040f,.046f));
            var glass = MaterialFor("Glass reflection", new Color(.22f,.32f,.37f));
            var silver = MaterialFor("Machine frame", new Color(.50f,.55f,.59f));
            var mount = MaterialFor("Photometric fixture reference", new Color(1,.52f,.045f), true);
            var boxMark = MaterialFor("Module seating mark", new Color(.03f,1,.09f), true);
            var plugMark = MaterialFor("Connector insertion mark", new Color(1,.035f,.84f), true);
            var lockMark = MaterialFor("Secondary lock mark", new Color(.02f,.95f,1), true);
            var board = MaterialFor("Fuse and junction panel", new Color(.67f,.65f,.54f));

            var asphalt = MaterialFor("Inspection asphalt", new Color(.13f,.17f,.20f));
            var okLane = MaterialFor("OK lane paint", new Color(.08f,.35f,.20f));
            var ngLane = MaterialFor("Rework lane paint", new Color(.49f,.234f,.07f));
            RouteFloor(asphalt, okLane, ngLane, shell);
            Part("Vehicle underbody", new Vector3(0,.26f,0), new Vector3(1.64f,.20f,4.24f), trim);
            Part("Front bumper", new Vector3(0,.50f,-2.08f), new Vector3(1.83f,.37f,.21f), shell);
            Part("Closed bonnet", new Vector3(0,.78f,-1.48f), new Vector3(1.79f,.14f,1.18f), shell);
            Part("Rear deck", new Vector3(0,.73f,1.65f), new Vector3(1.80f,.24f,.91f), shell);
            Part("Roof", new Vector3(0,1.52f,.43f), new Vector3(1.70f,.103f,1.63f), shell);
            Part("Windshield", new Vector3(0,1.12f,-.68f), new Vector3(1.55f,.048f,.60f),glass)
                .localRotation = Quaternion.Euler(-43,0,0);
            Part("Rear windshield", new Vector3(0,1.22f,1.28f), new Vector3(1.53f,.053f,.64f),glass)
                .localRotation = Quaternion.Euler(44,0,0);
            Part("Passenger-side body", new Vector3(-.86f,.66f,.12f), new Vector3(.14f,.55f,2.52f),shell);
            Part("Driver side rear door", new Vector3(.88f,.66f,.99f), new Vector3(.16f,.56f,1.13f),shell);
            Part("Driver sill", new Vector3(.88f,.35f,-.10f), new Vector3(.13f,.17f,1.48f),shell);
            Part("Dash top", new Vector3(0,1.01f,-.70f), new Vector3(1.58f,.095f,.38f),trim);
            Part("Dashboard lower trim", new Vector3(.29f,.69f,-.67f), new Vector3(.29f,.39f,.45f),trim);
            Part("Driver seat cushion", new Vector3(.45f,.58f,.29f), new Vector3(.46f,.20f,.45f),trim);
            Part("Driver seat back", new Vector3(.45f,.89f,.55f), new Vector3(.43f,.61f,.15f),trim)
                .localRotation = Quaternion.Euler(-11,0,0);
            Part("Headrest", new Vector3(.45f,1.27f,.59f),new Vector3(.23f,.23f,.13f),trim);
            for (int side = -1; side <= 1; side += 2)
            {
                Part("Front fender", new Vector3(side*.89f,.69f,-1.39f), new Vector3(.16f,.29f,1.08f),shell);
                Part("Pillar B", new Vector3(side*.84f,1.16f,.47f), new Vector3(.086f,.71f,.10f),shell);
                foreach (float z in new[] {-1.34f,1.36f})
                {
                    Part("Tyre", new Vector3(side*.90f,.37f,z), new Vector3(.67f,.096f,.67f),rubber,
                        shape: PrimitiveType.Cylinder).localRotation = Quaternion.Euler(0,0,90);
                    Part("Wheel face", new Vector3(side*.996f,.37f,z), new Vector3(.40f,.010f,.40f),silver,
                        shape: PrimitiveType.Cylinder).localRotation = Quaternion.Euler(0,0,90);
                }
                Part("Headlamp lens",new Vector3(side*.65f,.70f,-2.064f),new Vector3(.36f,.115f,.13f),silver);
            }
            var door = Group("Open driver door", vehicle);
            driverDoor = door;
            door.localPosition = new Vector3(.86f,.61f,-.94f);
            door.localRotation = Quaternion.Euler(0,114,0);
            Part("Door outer skin",new Vector3(0,0,.50f),new Vector3(.093f,.55f,1.01f),shell,door);
            Part("Interior door trim",new Vector3(-.062f,.043f,.49f),new Vector3(.049f,.41f,.94f),trim,door);
            Part("Window belt rail",new Vector3(0,.28f,.52f),new Vector3(.082f,.07f,1.02f),shell,door);
            Part("Door window header",new Vector3(0,.72f,.54f),new Vector3(.053f,.049f,.79f),shell,door);
            foreach (float z in new[] {.17f,.92f})
                Part("Door window upright",new Vector3(0,.50f,z),new Vector3(.05f,.46f,.046f),shell,door);
            Part("Door grab handle",new Vector3(-.103f,.12f,.53f),new Vector3(.062f,.046f,.30f),silver,door);

            Part("Dash side mounting bracket", new Vector3(.616f,.74f,-.57f), new Vector3(.15f,.45f,.67f), trim);
            foreach (Vector3 witness in ReferenceMounts)
                Part("Bracket-mounted orange witness", witness, new Vector3(.019f,.029f,.030f), mount);
            housing = Group("Installed cabin junction box", vehicle);
            Part("Module carrier", new Vector3(.675f,.754f,-.57f), new Vector3(.10f,.337f,.58f),board,housing);
            Part("Mounting position witness", ReferenceModule, new Vector3(.013f,.034f,.036f), boxMark,housing);
            for (int i = 0; i < 9; i++)
                Part("Fuse", new Vector3(.741f,.839f,-.786f + i * .054f),
                    new Vector3(.033f,.064f,.026f), i % 2 == 0 ? trim : silver,housing);
            for (int i = 0; i < PortZ.Length; i++)
            {
                float z = PortZ[i];
                Part("Fixed socket", new Vector3(.740f,.690f,z),new Vector3(.073f,.104f,.106f),silver,housing);
                connectors[i] = Group("Installed harness connector " + (i + 1), housing);
                Part("Plug shell", new Vector3(-.026f,.008f,0),new Vector3(.074f,.093f,.093f),trim,connectors[i]);
                Part("Magenta plug witness", Vector3.zero,new Vector3(.012f,.024f,.028f),plugMark,connectors[i]);
                for (int j = -1; j < 2; j++)
                {
                    var cable = Part("Harness wire",new Vector3(-.015f,-.084f,j*.024f),
                        new Vector3(.015f,.118f,.013f), j == 0 ? silver : trim,connectors[i]);
                    cable.localRotation = Quaternion.Euler(0,0,-18);
                }
                locks[i] = Group("Secondary connector lock " + (i + 1), housing);
                Part("Cyan lock witness", Vector3.zero,new Vector3(.012f,.022f,.029f),lockMark,locks[i]);
            }
            shield = Part("Occluding trim cover", new Vector3(.976f,.788f,-.58f), new Vector3(.035f,.39f,.53f),trim).gameObject;
            Part("Door-side camera stand", new Vector3(1.74f,.59f,-.18f),new Vector3(.10f,1.1f,.10f),silver,transform);
            Part("Camera body", CameraEye + new Vector3(.085f,.017f,.02f),new Vector3(.15f,.128f,.14f),trim,transform);
            Part("Camera lens rim", CameraEye + new Vector3(.020f,.007f,.006f),new Vector3(.112f,.022f,.112f),silver,transform,
                shape: PrimitiveType.Cylinder).localRotation = Quaternion.Euler(0,0,90);
        }

        void OnDestroy()
        {
            if (inspectionCamera) inspectionCamera.targetTexture = null;
            if (feed) { feed.Release(); Destroy(feed); }
            if (frame) Destroy(frame);
            foreach (var material in paint) Destroy(material);
        }
    }
}
