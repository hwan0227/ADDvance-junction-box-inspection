using UnityEngine;

namespace ADDvance
{
    public sealed partial class FactoryDemo
    {
        enum SequenceStage { Factory, Infeed, Edge, Diversion, Vlm, Sorting, Trace }

        const int FeaturedUnitId = 7;
        const float DemoBeltSpeed = 3.8f;
        static readonly Rect SequenceMain = new Rect(24, 107, 916, 554);
        static readonly Rect SequenceTop = new Rect(956, 107, 460, 265);
        static readonly Rect SequenceDetail = new Rect(956, 396, 460, 265);
        static readonly Color SequenceInk = new Color(.042f, .06f, .085f);
        static readonly Color SequenceTile = new Color(.076f, .105f, .14f);
        static readonly Color RejectAccent = new Color(1, .33f, .35f);
        static readonly string[] SequenceTitles =
        {
            "Factory overview", "Mixed-model infeed", "Edge vision inspection",
            "Selective recheck routing", "VLM verification", "OK / NG separation", "Product traceability"
        };
        static readonly string[] SequenceSteps =
        {
            "01  OVERVIEW", "02  INFEED", "03  EDGE", "04  ROUTE", "05  VLM", "06  SORT", "07  TRACE"
        };
        static readonly string[] SequenceCaptions =
        {
            "Automotive junction-box inspection cell | 4-slot and 6-slot products",
            "Assembled junction boxes arrive on the same conveyor. Each sample carries a product ID and recipe.",
            "At the vision station, the sample is checked for fuse presence, placement and color.",
            "Confident decisions continue to sorting. An uncertain result takes the branch to VLM.",
            "The second station reviews the uncertain sample. This sample has a wrong-color fuse.",
            "Accepted parts stay on the main belt. The reject actuator diverts failed parts to the NG bin.",
            "The record connects the product ID, Edge result, VLM result and final bin."
        };

        readonly FactoryFlow.Unit[] sequenceCases = new FactoryFlow.Unit[3];
        bool sequenceActive, sequencePaused, sequenceCut;
        bool sequencePreviousVlm;
        float sequencePreviousSpeed, sequencePreviousInterval, sequenceStageTime;
        SequenceStage sequenceStage;
        FactoryFlow.Unit sequenceUnit;
        Camera sequenceTopCamera, sequenceDetailCamera;
        RenderTexture sequenceTopTexture, sequenceDetailTexture;

        void StartSequence()
        {
            if (!sequenceActive)
            {
                sequencePreviousVlm = UseVlm;
                sequencePreviousSpeed = speed;
                sequencePreviousInterval = feedInterval;
            }
            ResetLine();
            System.Array.Clear(sequenceCases, 0, sequenceCases.Length);
            sequenceUnit = null;
            sequenceActive = true;
            sequencePaused = false;
            followProduct = expandFeed = false;
            UseVlm = true;
            speed = DemoBeltSpeed;
            feedInterval = 1.25f;
            Flow.FeedLimit = FeaturedUnitId;
            if (!sequenceTopCamera)
            {
                sequenceTopCamera = CreateSequenceCamera("Sequence overhead", out sequenceTopTexture);
                sequenceDetailCamera = CreateSequenceCamera("Sequence product tracking", out sequenceDetailTexture);
                sequenceTopCamera.orthographic = true;
                sequenceTopCamera.orthographicSize = 23.5f;
                sequenceTopCamera.transform.SetPositionAndRotation(
                    new Vector3(5, 73, -3), Quaternion.LookRotation(Vector3.down, Vector3.forward));
            }
            CutSequence(SequenceStage.Factory);
        }

        Camera CreateSequenceCamera(string cameraName, out RenderTexture texture)
        {
            var cameraObject = new GameObject(cameraName);
            cameraObject.transform.SetParent(transform, false);
            var camera = cameraObject.AddComponent<Camera>();
            camera.enabled = false;
            camera.CopyFrom(presentationCamera);
            camera.enabled = false;
            texture = new RenderTexture(640, 368, 24) {name = cameraName};
            camera.targetTexture = texture;
            camera.rect = new Rect(0, 0, 1, 1);
            camera.aspect = 640f / 368f;
            return camera;
        }

        void ExitSequence()
        {
            ResetLine();
            UseVlm = sequencePreviousVlm;
            speed = sequencePreviousSpeed;
            feedInterval = sequencePreviousInterval;
            sequenceActive = false;
            SetView(0);
            ReleaseSequenceCamera();
            presentationCamera.transform.SetPositionAndRotation(
                FactoryPlantExpansion.LineEye,
                Quaternion.LookRotation(FactoryPlantExpansion.LineTarget - FactoryPlantExpansion.LineEye));
        }

        void ReleaseSequenceCamera()
        {
            ReleaseSequenceCamera(ref sequenceTopCamera, ref sequenceTopTexture);
            ReleaseSequenceCamera(ref sequenceDetailCamera, ref sequenceDetailTexture);
        }

        static void ReleaseSequenceCamera(ref Camera camera, ref RenderTexture texture)
        {
            if (camera)
            {
                camera.targetTexture = null;
                Destroy(camera.gameObject);
            }
            if (texture)
            {
                texture.Release();
                Destroy(texture);
            }
            camera = null;
            texture = null;
        }

        void CutSequence(SequenceStage stage)
        {
            sequenceStage = stage;
            sequenceStageTime = 0;
            sequenceCut = true;
            feedTime = 1;
        }

        void UpdateSequence()
        {
            float dt = Time.unscaledDeltaTime;
            if (!sequencePaused) StepSequence(dt);

            float scale = Mathf.Min(Screen.width / 1440f, Screen.height / 900f);
            presentationCamera.pixelRect = new Rect(
                (Screen.width - 1440f * scale) / 2 + SequenceMain.x * scale,
                (Screen.height - 900f * scale) / 2 + (900f - SequenceMain.yMax) * scale,
                SequenceMain.width * scale, SequenceMain.height * scale);
            Vector3 target = SequenceProductPoint();
            SetSequenceMainCamera(target, dt);

            feedTime += dt;
            if (feedTime < (performanceMode ? .24f : .1f)) return;
            feedTime = 0;
            sequenceTopCamera.Render();
            if (sequenceStage == SequenceStage.Edge) inspectionCamera.Render();
            else if (sequenceStage == SequenceStage.Vlm) vlmCamera.Render();
            else
            {
                Vector3 detailEye = target + new Vector3(-2.25f, 1.9f, -2.6f);
                sequenceDetailCamera.transform.SetPositionAndRotation(detailEye, Quaternion.LookRotation(target - detailEye));
                sequenceDetailCamera.Render();
            }
        }

        void StepSequence(float dt)
        {
            sequenceStageTime += dt;
            if (sequenceStage == SequenceStage.Factory)
            {
                if (sequenceStageTime < 4f) return;
                StartLine();
                CutSequence(SequenceStage.Infeed);
            }
            if (sequenceStage == SequenceStage.Trace) return;

            AdvanceSimulation(dt);
            foreach (var unit in Flow.Units)
            {
                if (unit.Id == 2) sequenceCases[0] = unit;
                if (unit.Id == 3) sequenceCases[1] = unit;
                if (unit.Id != FeaturedUnitId) continue;
                sequenceCases[2] = sequenceUnit = unit;
            }
            if (sequenceUnit == null) return;

            switch (sequenceStage)
            {
                case SequenceStage.Infeed when sequenceUnit.X >= -4:
                    CutSequence(SequenceStage.Edge);
                    break;
                case SequenceStage.Edge when sequenceUnit.Z > .3f:
                    CutSequence(SequenceStage.Diversion);
                    break;
                case SequenceStage.Diversion when sequenceUnit.X >= 14 && sequenceUnit.Z > 7.9f:
                    CutSequence(SequenceStage.Vlm);
                    break;
                case SequenceStage.Vlm when sequenceUnit.Reviewed && sequenceUnit.Z < 7.9f:
                    CutSequence(SequenceStage.Sorting);
                    break;
                case SequenceStage.Sorting when Flow.SortedPass + Flow.SortedFail == FeaturedUnitId:
                    PauseLine();
                    CutSequence(SequenceStage.Trace);
                    break;
            }
        }

        Vector3 SequenceProductPoint()
        {
            if (sequenceUnit != null) return new Vector3(sequenceUnit.X, 1.65f, sequenceUnit.Z);
            return new Vector3(-23, 1.65f, 0);
        }

        void SetSequenceMainCamera(Vector3 product, float dt)
        {
            Vector3 eye, target;
            switch (sequenceStage)
            {
                case SequenceStage.Factory:
                    eye = FactoryPlantExpansion.SiteEye;
                    target = FactoryPlantExpansion.SiteTarget;
                    break;
                case SequenceStage.Infeed:
                    target = product;
                    eye = target + new Vector3(-4, 3.9f, -6);
                    break;
                case SequenceStage.Edge:
                    eye = eyes[2]; target = targets[2]; break;
                case SequenceStage.Diversion:
                    target = new Vector3(11, 1, 4);
                    eye = new Vector3(19, 17, -12);
                    break;
                case SequenceStage.Vlm:
                    eye = eyes[3]; target = targets[3]; break;
                case SequenceStage.Sorting:
                    eye = new Vector3(35, 10, -14);
                    target = new Vector3(28, 1, -2.5f);
                    break;
                default:
                    eye = new Vector3(44, 20, -16);
                    target = new Vector3(21, 1, 0);
                    break;
            }
            float blend = sequenceCut ? 1 : 1 - Mathf.Exp(-dt * 6);
            var cameraTransform = presentationCamera.transform;
            var rotation = Quaternion.LookRotation(target - eye);
            cameraTransform.SetPositionAndRotation(
                Vector3.Lerp(cameraTransform.position, eye, blend),
                Quaternion.Slerp(cameraTransform.rotation, rotation, blend));
            sequenceCut = false;
        }

        void DrawSequence()
        {
            int current = (int)sequenceStage;
            Panel(new Rect(0, 0, 1440, 107), SequenceInk);
            Panel(new Rect(0, 107, 24, 554), SequenceInk);
            Panel(new Rect(940, 107, 500, 554), SequenceInk);
            Panel(new Rect(0, 661, 1440, 239), SequenceInk);

            Label(24, 16, 730, "ADDvance  /  JUNCTION BOX INSPECTION", title);
            Label(24, 54, 900, "END-OF-LINE VISUAL INSPECTION     /     AUTOMOTIVE ELECTRICAL ASSEMBLY", small);
            Label(1150, 26, 265, "SIMULATION  /  NO LIVE AI", body);
            Label(28, 83, 590, "LINE VIEW  /  " + SequenceTitles[current].ToUpperInvariant(), small);
            Label(956, 83, 350, "TOP VIEW  /  CONVEYOR ROUTE", small);
            GUI.DrawTexture(SequenceTop, sequenceTopTexture, ScaleMode.ScaleToFit, false);
            DrawSequenceRoute();
            string detail = sequenceStage == SequenceStage.Edge ? "EDGE CAMERA" :
                sequenceStage == SequenceStage.Vlm ? "VLM CAMERA" : "PRODUCT CLOSE-UP";
            Label(956, 372, 460, detail, small);
            var detailTexture = sequenceStage == SequenceStage.Edge ? feed :
                sequenceStage == SequenceStage.Vlm ? vlmFeed : sequenceDetailTexture;
            Panel(SequenceDetail, SequenceTile);
            GUI.DrawTexture(SequenceDetail, detailTexture, ScaleMode.ScaleToFit, false);

            for (int i = 0; i < SequenceSteps.Length; i++)
            {
                float x = 24 + i * 200;
                Panel(new Rect(x, 678, 192, 31), SequenceTile);
                if (i == current) Panel(new Rect(x, 678, 192, 3), cyan);
                Label(x + 8, 685, 184, SequenceSteps[i], small);
            }
            Label(24, 719, 1380, SequenceCaptions[current], body);

            for (int i = 0; i < sequenceCases.Length; i++)
            {
                var unit = sequenceCases[i];
                if (unit == null) continue;
                float x = 24 + 465 * i;
                Panel(new Rect(x, 760, 454, 62), SequenceTile);
                if (unit.Decided) Panel(new Rect(x, 760, 3, 62), unit.FinalFail ? RejectAccent : green);
                Label(x + 13, 765, 428, UnitLabel(unit), body);
                string final = unit.Decided ? unit.FinalFail ? "NG" : "OK" : "PENDING";
                Label(x + 13, 792, 428, $"EDGE  {unit.Edge}    /    VLM  {unit.Vlm}    /    FINAL  {final}", small);
            }
            Label(24, 849, 670, $"Fed {Sequence}    /    VLM rechecks {Rechecked}    /    OK bins {SortedPass}    /    NG bins {SortedFail}", body);
            if (GUI.Button(new Rect(935, 846, 151, 30), sequencePaused ? "RESUME" : "PAUSE", button))
                sequencePaused = !sequencePaused;
            if (GUI.Button(new Rect(1095, 846, 151, 30), "REPLAY", button)) StartSequence();
            if (GUI.Button(new Rect(1255, 846, 161, 30), "BACK TO CONTROL", button)) ExitSequence();
        }

        void DrawSequenceRoute()
        {
            // Match the displayed render texture. It has a slightly wider aspect than the panel.
            float imageHeight = SequenceTop.width * sequenceTopTexture.height / sequenceTopTexture.width;
            var image = new Rect(SequenceTop.x, SequenceTop.center.y - imageHeight / 2,
                SequenceTop.width, imageHeight);

            Vector2 entry = RoutePoint(image, Flow.Entry.X, Flow.Entry.Z);
            Vector2 edge = RoutePoint(image, Flow.EdgeStation.X, Flow.EdgeStation.Z);
            Vector2 split = RoutePoint(image, Flow.Split.X, Flow.Split.Z);
            Vector2 vlm = RoutePoint(image, Flow.VlmStation.X, Flow.VlmStation.Z);
            Vector2 sorter = RoutePoint(image, Flow.Sorter.X, Flow.Sorter.Z);
            Vector2 ok = RoutePoint(image, 34, 0);
            Vector2 ng = RoutePoint(image, 34, -6);

            RouteLine(entry, ok, cyan);
            RouteLine(split, new Vector2(split.x, vlm.y), amber);
            RouteLine(new Vector2(split.x, vlm.y), RoutePoint(image, 20, 8), amber);
            RouteLine(RoutePoint(image, 20, 8), RoutePoint(image, 20, 0), amber);
            RouteLine(sorter, new Vector2(sorter.x, ng.y), RejectAccent);
            RouteLine(new Vector2(sorter.x, ng.y), ng, RejectAccent);
            RouteTag(edge, "EDGE", -21, -22);
            RouteTag(vlm, "VLM", -18, -22);
            RouteTag(ok, "OK", -14, -22);
            RouteTag(ng, "NG", -14, 6);
            foreach (var unit in Flow.Units)
            {
                Vector2 p = RoutePoint(image, unit.X, unit.Z);
                bool featured = unit.Id == FeaturedUnitId;
                float radius = featured ? 4 : 2;
                Panel(new Rect(p.x - radius, p.y - radius, radius * 2, radius * 2),
                    featured ? amber : Color.white);
                if (featured) RouteTag(p, "JB-0007", -26, 8);
            }
        }

        Vector2 RoutePoint(Rect image, float x, float z)
        {
            Vector3 p = sequenceTopCamera.WorldToViewportPoint(new Vector3(x, 1.65f, z));
            return new Vector2(image.x + image.width * p.x, image.y + image.height * (1 - p.y));
        }

        void RouteLine(Vector2 start, Vector2 end, Color color)
        {
            Panel(new Rect(Mathf.Min(start.x, end.x) - 1, Mathf.Min(start.y, end.y) - 1,
                Mathf.Abs(end.x - start.x) + 2, Mathf.Abs(end.y - start.y) + 2), color);
        }

        void RouteTag(Vector2 point, string value, float xOffset, float yOffset)
        {
            float x = point.x + xOffset;
            float y = point.y + yOffset;
            Panel(new Rect(x, y, value.Length * 8 + 8, 19), SequenceInk);
            Label(x + 4, y + 1, 66, value, small);
        }

        static string UnitLabel(FactoryFlow.Unit unit)
        {
            return $"JB-{unit.Id:D4}   /   {unit.SlotCount} slots   /   Recipe {(char)('A' + unit.Profile)}";
        }
    }
}
