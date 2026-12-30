using UnityEngine;

namespace ADDvance
{
    internal static class FactoryFitVision
    {
        internal enum Paint { Orange, Green, Pink, Cyan }
        internal enum Verdict { Pass, Fail, Review }

        internal struct Mark
        {
            public bool Visible;
            public Vector2 Center;
            public RectInt Bounds;
        }

        internal static Mark Find(Color32[] frame, int width, int height, Vector2 center, int radius, Paint paint)
        {
            int left = Mathf.Max(0, Mathf.FloorToInt(center.x) - radius);
            int right = Mathf.Min(width - 1, Mathf.CeilToInt(center.x) + radius);
            int bottom = Mathf.Max(0, Mathf.FloorToInt(center.y) - radius);
            int top = Mathf.Min(height - 1, Mathf.CeilToInt(center.y) + radius);
            int minX = width, minY = height, maxX = 0, maxY = 0, count = 0;
            float sumX = 0, sumY = 0;
            for (int y = bottom; y <= top; y++)
            {
                for (int x = left; x <= right; x++)
                {
                    if (!Matches(frame[y * width + x], paint)) continue;
                    count++;
                    sumX += x; sumY += y;
                    minX = Mathf.Min(minX, x); minY = Mathf.Min(minY, y);
                    maxX = Mathf.Max(maxX, x); maxY = Mathf.Max(maxY, y);
                }
            }
            if (count < 9 || minX == left || maxX == right || minY == bottom || maxY == top)
                return default;
            return new Mark
            {
                Visible = true,
                Center = new Vector2(sumX / count, sumY / count),
                Bounds = new RectInt(minX, minY, maxX - minX + 1, maxY - minY + 1)
            };
        }

        internal static Verdict Compare(Mark measured, Vector2 expected, float tolerance)
        {
            if (!measured.Visible) return Verdict.Review;
            return Vector2.Distance(measured.Center, expected) > tolerance ? Verdict.Fail : Verdict.Pass;
        }

        static bool Matches(Color32 p, Paint paint)
        {
            switch (paint)
            {
                case Paint.Orange: return p.r > 200 && p.g >= 86 && p.g < 184 && p.b < 70;
                case Paint.Green: return p.g > 195 && p.r < 85 && p.b < 105;
                case Paint.Pink: return p.r > 190 && p.b > 162 && p.g < 94;
                case Paint.Cyan: return p.g > 174 && p.b > 190 && p.r < 94;
                default: return false;
            }
        }
    }
}
