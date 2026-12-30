using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;

namespace ADDvance
{
    public sealed class FactoryPlantExpansion : MonoBehaviour
    {
        internal static readonly Vector3 LineEye = new Vector3(39, 14, -34);
        internal static readonly Vector3 LineTarget = new Vector3(10, 2, 3);
        internal static readonly Vector3 SiteEye = new Vector3(90, 86, -111);
        internal static readonly Vector3 SiteTarget = new Vector3(4, 1, -13);
        internal static readonly Vector3 MapEye = new Vector3(4, 112, -9.5f);
        internal static readonly Vector3 MapTarget = new Vector3(4, 0, -9.49f);
        internal static readonly Vector3 DocksEye = new Vector3(62, 8, -29);
        internal static readonly Vector3 DocksTarget = new Vector3(50, 1.8f, -4);
        internal const int SiteView = 8;
        internal const int DocksView = 9;
        internal const float DashboardWidth = 1600;
        internal const float DashboardHeight = 900;
        internal static readonly Rect DashboardCamera = new Rect(18, 110, 1224, 670);

        [Serializable]
        sealed class ShellData
        {
            public BoxData[] boxes;
            public SignData[] signs;
        }

        [Serializable]
        sealed class BoxData
        {
            public string name;
            public int material;
            public Vector3 position, size;
            public Quaternion rotation;
        }

        [Serializable]
        sealed class SignData
        {
            public string text;
            public Vector3 position;
            public Quaternion rotation;
            public float size;
        }

        sealed class Sector
        {
            public readonly List<Vector3> vertices = new List<Vector3>();
            public readonly List<Vector3> normals = new List<Vector3>();
            public readonly List<Vector2> uvs = new List<Vector2>();
            public readonly List<int> indices = new List<int>();
            public Material material;
            public bool castsShadows;
        }

        static readonly string[] MaterialNames =
        {
            "Brushed stainless steel", "Graphite powder coat", null, "Machine enamel",
            "Safety yellow", null, null, null, null, "Industrial blue", "Satin concrete",
            null, "Timber pallet slats", null, "Warehouse rack charcoal", "Rack beam orange", "Aisle epoxy slate"
        };
        static readonly Vector3[] FaceNormals =
        {
            Vector3.right, Vector3.left, Vector3.up, Vector3.down, Vector3.forward, Vector3.back
        };
        readonly List<Mesh> meshes = new List<Mesh>();

        internal static void Attach(Transform factory)
        {
            if (factory.GetComponentInChildren<FactoryPlantExpansion>(true)) return;
            var layout = Resources.Load<TextAsset>("ADDvance/ExpandedPlant");
            if (!layout)
            {
                Debug.LogWarning("ADDvance expanded plant layout is missing.", factory);
                return;
            }
            var existingMaterials = new Dictionary<string, Material>(StringComparer.Ordinal);
            foreach (var renderer in factory.GetComponentsInChildren<MeshRenderer>(true))
            {
                if (renderer.sharedMaterial)
                    existingMaterials[renderer.sharedMaterial.name] = renderer.sharedMaterial;
            }
            var root = new GameObject("Plant expansion | 124 x 85 m");
            root.transform.SetParent(factory, false);
            root.AddComponent<FactoryPlantExpansion>().Build(
                JsonUtility.FromJson<ShellData>(layout.text), existingMaterials);
        }

        internal static Rect ToGameViewport(Rect panel)
        {
            float scale = Mathf.Min(Screen.width / DashboardWidth, Screen.height / DashboardHeight);
            return new Rect(
                (Screen.width - DashboardWidth * scale) / 2 + panel.x * scale,
                (Screen.height - DashboardHeight * scale) / 2 + (DashboardHeight - panel.yMax) * scale,
                panel.width * scale, panel.height * scale);
        }

        void Build(ShellData data, Dictionary<string, Material> materials)
        {
            var sectors = new Dictionary<(int, int, int, bool), Sector>();
            foreach (var box in data.boxes)
            {
                if (!materials.TryGetValue(MaterialNames[box.material], out var material)) continue;
                bool castsShadows = box.size.y >= .04f;
                var key = (Mathf.FloorToInt(box.position.x / 26), Mathf.FloorToInt(box.position.z / 26),
                    box.material, castsShadows);
                if (!sectors.TryGetValue(key, out var sector))
                {
                    sector = new Sector { material = material, castsShadows = castsShadows };
                    sectors.Add(key, sector);
                }
                AppendBox(sector, box);
            }
            foreach (var pair in sectors)
            {
                var sector = pair.Value;
                var mesh = new Mesh { name = "Plant sector", indexFormat = IndexFormat.UInt32 };
                mesh.SetVertices(sector.vertices);
                mesh.SetNormals(sector.normals);
                mesh.SetUVs(0, sector.uvs);
                mesh.SetTriangles(sector.indices, 0, true);
                meshes.Add(mesh);
                var obj = new GameObject("Sector " + pair.Key.Item1 + " / " + pair.Key.Item2 + " - " + sector.material.name);
                obj.transform.SetParent(transform, false);
                obj.AddComponent<MeshFilter>().sharedMesh = mesh;
                var renderer = obj.AddComponent<MeshRenderer>();
                renderer.sharedMaterial = sector.material;
                renderer.shadowCastingMode = sector.castsShadows ? ShadowCastingMode.On : ShadowCastingMode.Off;
            }
            foreach (var sign in data.signs)
            {
                var obj = new GameObject(sign.text);
                obj.transform.SetParent(transform, false);
                obj.transform.SetLocalPositionAndRotation(sign.position, sign.rotation);
                var text = obj.AddComponent<TextMesh>();
                text.text = sign.text;
                text.characterSize = sign.size;
                text.fontSize = 64;
                text.anchor = TextAnchor.MiddleCenter;
                text.color = Color.white;
                obj.GetComponent<MeshRenderer>().shadowCastingMode = ShadowCastingMode.Off;
            }
        }

        static void AppendBox(Sector sector, BoxData box)
        {
            Vector3 half = box.size * .5f;
            foreach (Vector3 normal in FaceNormals)
            {
                Vector3 u = Vector3.Cross(normal, Mathf.Abs(normal.y) > .5f ? Vector3.forward : Vector3.up);
                Vector3 v = Vector3.Cross(normal, u);
                int start = sector.vertices.Count;
                for (int y = 0; y < 2; y++)
                {
                    for (int x = 0; x < 2; x++)
                    {
                        Vector3 corner = normal + u * (2 * x - 1) + v * (2 * y - 1);
                        sector.vertices.Add(box.position + box.rotation * Vector3.Scale(corner, half));
                        sector.normals.Add(box.rotation * normal);
                        sector.uvs.Add(new Vector2(x, y));
                    }
                }
                sector.indices.Add(start);
                sector.indices.Add(start + 1);
                sector.indices.Add(start + 3);
                sector.indices.Add(start);
                sector.indices.Add(start + 3);
                sector.indices.Add(start + 2);
            }
        }

        void OnDestroy()
        {
            foreach (var mesh in meshes) Destroy(mesh);
        }
    }
}
