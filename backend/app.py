import os
from datetime import datetime, timezone

from flask import Flask, jsonify, request, send_from_directory
from bson import ObjectId
from pymongo import MongoClient
from werkzeug.utils import secure_filename


def create_app() -> Flask:
    app = Flask(__name__)

    # Config (override via env vars)
    app.config["MONGO_URI"] = os.environ.get("MONGO_URI", "mongodb://localhost:27017")
    app.config["MONGO_DB_NAME"] = os.environ.get("MONGO_DB_NAME", "sports_talent")
    app.config["UPLOAD_FOLDER"] = os.environ.get(
        "UPLOAD_FOLDER", os.path.join(os.path.dirname(__file__), "uploads")
    )
    # Adjust as desired
    app.config["MAX_CONTENT_LENGTH"] = int(
        os.environ.get("MAX_CONTENT_LENGTH", str(1024 * 1024 * 500))  # 500MB
    )

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    mongo_client = MongoClient(app.config["MONGO_URI"])
    videos_collection = mongo_client[app.config["MONGO_DB_NAME"]]["videos"]
    results_collection = mongo_client[app.config["MONGO_DB_NAME"]]["results"]

    def _json_safe(value):
        if isinstance(value, datetime):
            return value.astimezone(timezone.utc).isoformat()
        if isinstance(value, ObjectId):
            return str(value)
        return value

    def _clamp(value: float, lo: float, hi: float) -> float:
        return max(lo, min(hi, value))

    def _normalize_to_100(value: float, vmin: float, vmax: float) -> float:
        """
        Normalize a raw metric to 0..100 using a fixed min/max range.
        """
        if vmax <= vmin:
            return 0.0
        x = (value - vmin) / (vmax - vmin)
        return 100.0 * _clamp(x, 0.0, 1.0)

    def score_football_performance(speed: float, balance: float, stride_length: float) -> dict:
        """
        Inputs:
          speed, balance, stride_length (raw metrics)

        Returns (normalized + overall score):
          { speed, balance, stride_length, overall_score }

        Notes:
        - Balance is assumed already on 0..100 scale.
        - Speed/stride_length are normalized using configurable ranges because
          they may be in pixels/sec and pixels respectively.
        """
        # Tune these ranges for your videos/camera setup (or set env vars)
        speed_min = float(os.environ.get("SCORE_SPEED_MIN", "0"))
        speed_max = float(os.environ.get("SCORE_SPEED_MAX", "1200"))
        stride_min = float(os.environ.get("SCORE_STRIDE_MIN", "0"))
        stride_max = float(os.environ.get("SCORE_STRIDE_MAX", "400"))

        speed_n = _normalize_to_100(float(speed or 0.0), speed_min, speed_max)
        balance_n = _clamp(float(balance or 0.0), 0.0, 100.0)
        stride_n = _normalize_to_100(float(stride_length or 0.0), stride_min, stride_max)

        overall = (speed_n * 0.4) + (balance_n * 0.3) + (stride_n * 0.3)
        overall = _clamp(overall, 0.0, 100.0)

        return {
            "speed": float(speed_n),
            "balance": float(balance_n),
            "stride_length": float(stride_n),
            "overall_score": float(overall),
        }

    def _analyze_football_drill_video(video_path: str) -> dict:
        """
        Returns:
          { speed: number, balance: number, stride_length: number }

        Notes:
        - Speed/stride_length are in pixel units (no camera calibration).
        - Uses frame sampling for efficiency.
        - Skips frames with missing pose safely.
        """
        import math

        import cv2
        import mediapipe as mp

        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            raise ValueError("Unable to open video")

        fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
        if fps <= 1e-6:
            fps = 30.0

        # Efficiency controls
        target_analysis_fps = 10.0
        frame_step = max(1, int(round(fps / target_analysis_fps)))

        mp_pose = mp.solutions.pose
        pose = mp_pose.Pose(
            static_image_mode=False,
            model_complexity=1,
            smooth_landmarks=True,
            enable_segmentation=False,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5,
        )

        # For speed: use midpoint of ankles when available; fall back to hips.
        prev_point = None  # (x_px, y_px)
        total_dist = 0.0
        total_time = 0.0

        # Stride length proxy: ankle-to-ankle distance per valid frame
        ankle_dist_sum = 0.0
        ankle_dist_n = 0

        # Balance proxy: how steady torso center is (lower variance => higher score)
        torso_offsets = []  # normalized offset from image center

        frame_idx = 0
        valid_frames = 0

        try:
            while True:
                ok, frame = cap.read()
                if not ok:
                    break

                if frame_idx % frame_step != 0:
                    frame_idx += 1
                    continue

                h, w = frame.shape[:2]
                if h == 0 or w == 0:
                    frame_idx += 1
                    continue

                # MediaPipe expects RGB
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                results = pose.process(rgb)

                if not results.pose_landmarks:
                    frame_idx += 1
                    continue

                lm = results.pose_landmarks.landmark

                def _xy(idx: int):
                    p = lm[idx]
                    # visibility can be noisy; guard with a small threshold
                    if getattr(p, "visibility", 1.0) < 0.5:
                        return None
                    return (p.x * w, p.y * h)

                left_ankle = _xy(mp_pose.PoseLandmark.LEFT_ANKLE.value)
                right_ankle = _xy(mp_pose.PoseLandmark.RIGHT_ANKLE.value)
                left_hip = _xy(mp_pose.PoseLandmark.LEFT_HIP.value)
                right_hip = _xy(mp_pose.PoseLandmark.RIGHT_HIP.value)
                left_shoulder = _xy(mp_pose.PoseLandmark.LEFT_SHOULDER.value)
                right_shoulder = _xy(mp_pose.PoseLandmark.RIGHT_SHOULDER.value)

                # Point used for movement tracking
                point = None
                if left_ankle and right_ankle:
                    point = ((left_ankle[0] + right_ankle[0]) / 2.0, (left_ankle[1] + right_ankle[1]) / 2.0)
                elif left_hip and right_hip:
                    point = ((left_hip[0] + right_hip[0]) / 2.0, (left_hip[1] + right_hip[1]) / 2.0)

                # Speed (distance / time) across sampled frames
                if point is not None:
                    if prev_point is not None:
                        dx = point[0] - prev_point[0]
                        dy = point[1] - prev_point[1]
                        dist = math.hypot(dx, dy)
                        dt = frame_step / fps
                        total_dist += dist
                        total_time += dt
                    prev_point = point

                # Stride length proxy (ankle separation)
                if left_ankle and right_ankle:
                    ankle_dist_sum += math.hypot(left_ankle[0] - right_ankle[0], left_ankle[1] - right_ankle[1])
                    ankle_dist_n += 1

                # Balance proxy (torso center horizontal offset from image center)
                if left_shoulder and right_shoulder and left_hip and right_hip:
                    torso_x = (left_shoulder[0] + right_shoulder[0] + left_hip[0] + right_hip[0]) / 4.0
                    offset_norm = (torso_x - (w / 2.0)) / (w / 2.0)  # -1..1
                    torso_offsets.append(offset_norm)

                valid_frames += 1
                frame_idx += 1

        finally:
            cap.release()
            pose.close()

        if valid_frames == 0:
            return {"speed": 0.0, "balance": 0.0, "stride_length": 0.0}

        speed = (total_dist / total_time) if total_time > 1e-6 else 0.0
        stride_length = (ankle_dist_sum / ankle_dist_n) if ankle_dist_n > 0 else 0.0

        # Balance score: convert torso offset variance to 0..100 (higher is better)
        if len(torso_offsets) >= 2:
            mean = sum(torso_offsets) / len(torso_offsets)
            var = sum((x - mean) ** 2 for x in torso_offsets) / (len(torso_offsets) - 1)
            std = math.sqrt(max(var, 0.0))
            # Empirical mapping: std~0 => ~100, std>=0.25 => near 0
            balance = max(0.0, min(100.0, 100.0 * (1.0 - (std / 0.25))))
        else:
            balance = 0.0

        # Return numeric JSON-friendly values
        return {"speed": float(speed), "balance": float(balance), "stride_length": float(stride_length)}

    def _get_current_user_id() -> str:
        """
        Integrate with your existing auth. Common options:
        - Flask-JWT-Extended: get_jwt_identity()
        - Custom middleware: request.user.id
        For now, we accept X-User-Id for a drop-in example.
        """
        user_id = request.headers.get("X-User-Id")
        if not user_id:
            raise ValueError("Missing user identity")
        return user_id

    @app.post("/api/upload-video")
    def upload_video():
        try:
            user_id = _get_current_user_id()

            if "video" not in request.files:
                return (
                    jsonify(success=False, message="Missing video file field 'video'"),
                    400,
                )

            file = request.files["video"]
            if not file or file.filename is None or file.filename.strip() == "":
                return jsonify(success=False, message="No file selected"), 400

            drill_type = (request.form.get("drill_type") or "").strip()
            if not drill_type:
                return jsonify(success=False, message="Missing drill_type"), 400

            original_name = secure_filename(file.filename)
            if not original_name:
                return jsonify(success=False, message="Invalid filename"), 400

            # Avoid collisions by prefixing timestamp
            timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            saved_filename = f"{user_id}_{timestamp}_{original_name}"
            save_path = os.path.join(app.config["UPLOAD_FOLDER"], saved_filename)
            file.save(save_path)

            videos_collection.insert_one(
                {
                    "user_id": user_id,
                    "filename": saved_filename,
                    "sport": "football",
                    "drill_type": drill_type,
                    "upload_date": datetime.now(timezone.utc),
                }
            )

            return jsonify(success=True, message="Video uploaded successfully"), 200

        except ValueError as e:
            # Auth / validation errors
            return jsonify(success=False, message=str(e)), 401
        except Exception:
            # Unexpected server errors
            return jsonify(success=False, message="Upload failed"), 500

    @app.post("/api/analyze-video")
    def analyze_video():
        """
        Request body (JSON) OR form field:
          { "filename": "<saved filename>" }

        Response:
          { speed: number, balance: number, stride_length: number }
        """
        try:
            user_id = _get_current_user_id()

            filename = None
            if request.is_json:
                payload = request.get_json(silent=True) or {}
                filename = payload.get("filename")
            if not filename:
                filename = request.form.get("filename")

            if not filename or not isinstance(filename, str):
                return jsonify(success=False, message="Missing filename"), 400

            # Ensure user owns the file (basic authorization guard)
            doc = videos_collection.find_one({"user_id": user_id, "filename": filename, "sport": "football"})
            if not doc:
                return jsonify(success=False, message="Video not found"), 404

            safe_name = secure_filename(filename)
            if safe_name != filename:
                return jsonify(success=False, message="Invalid filename"), 400

            video_path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
            if not os.path.isfile(video_path):
                return jsonify(success=False, message="Video file missing on server"), 404

            metrics = _analyze_football_drill_video(video_path)
            scored = score_football_performance(
                speed=metrics.get("speed", 0.0),
                balance=metrics.get("balance", 0.0),
                stride_length=metrics.get("stride_length", 0.0),
            )

            # Persist results
            video_id = doc.get("_id")
            results_collection.insert_one(
                {
                    "user_id": user_id,
                    "video_id": str(video_id) if video_id is not None else "",
                    "filename": filename,
                    "sport": "football",
                    "speed": scored["speed"],
                    "balance": scored["balance"],
                    "stride_length": scored["stride_length"],
                    "overall_score": scored["overall_score"],
                    "created_at": datetime.now(timezone.utc),
                }
            )
            return jsonify(scored), 200

        except ValueError as e:
            return jsonify(success=False, message=str(e)), 401
        except Exception:
            return jsonify(success=False, message="Analysis failed"), 500

    @app.get("/api/results/<user_id>")
    def get_results(user_id: str):
        """
        Return latest analysis results for an athlete.
        """
        try:
            current_user_id = _get_current_user_id()
            if current_user_id != user_id:
                return jsonify(success=False, message="Forbidden"), 403

            limit = int(request.args.get("limit", "10"))
            limit = max(1, min(limit, 100))

            cursor = (
                results_collection.find({"user_id": user_id})
                .sort("created_at", -1)
                .limit(limit)
            )

            results = []
            for r in cursor:
                filename = r.get("filename", "") or ""
                results.append(
                    {
                        "user_id": r.get("user_id", ""),
                        "video_id": r.get("video_id", ""),
                        "filename": filename,
                        "video_url": f"/api/video/{filename}" if filename else "",
                        "sport": r.get("sport", "football"),
                        "speed": float(r.get("speed", 0.0) or 0.0),
                        "balance": float(r.get("balance", 0.0) or 0.0),
                        "stride_length": float(r.get("stride_length", 0.0) or 0.0),
                        "overall_score": float(r.get("overall_score", 0.0) or 0.0),
                        "created_at": _json_safe(r.get("created_at")),
                    }
                )

            return jsonify(results), 200

        except ValueError as e:
            return jsonify(success=False, message=str(e)), 401
        except Exception:
            return jsonify(success=False, message="Failed to fetch results"), 500

    @app.get("/api/leaderboard")
    def leaderboard():
        """
        Leaderboard of athletes by overall_score (desc).
        Query params:
          - sport: defaults to football
          - limit: defaults to 25 (max 100)

        Returns:
          [{ user_id, athlete_name, score, sport }]
        """
        try:
            _ = _get_current_user_id()  # auth gate; customize as needed

            sport = (request.args.get("sport") or "football").strip().lower()
            limit = int(request.args.get("limit", "25"))
            limit = max(1, min(limit, 100))

            match = {"sport": sport}
            if sport == "football":
                # Back-compat: treat missing sport as football
                match = {"$or": [{"sport": "football"}, {"sport": {"$exists": False}}]}

            pipeline = [
                {"$match": match},
                {"$sort": {"overall_score": -1, "created_at": -1}},
                # best score per athlete
                {
                    "$group": {
                        "_id": "$user_id",
                        "best_score": {"$first": "$overall_score"},
                        "sport": {"$first": {"$ifNull": ["$sport", "football"]}},
                    }
                },
                {"$sort": {"best_score": -1}},
                {"$limit": limit},
            ]

            rows = list(results_collection.aggregate(pipeline))
            out = []
            for r in rows:
                user_id = r.get("_id", "")
                out.append(
                    {
                        "user_id": user_id,
                        # No user profile collection defined yet; using user_id as display name.
                        "athlete_name": user_id,
                        "score": float(r.get("best_score", 0.0) or 0.0),
                        "sport": r.get("sport", sport),
                    }
                )

            return jsonify(out), 200

        except ValueError as e:
            return jsonify(success=False, message=str(e)), 401
        except Exception:
            return jsonify(success=False, message="Failed to load leaderboard"), 500

    @app.get("/api/video/<path:filename>")
    def get_video(filename: str):
        """
        Serve an uploaded video file (secured by user ownership).
        """
        try:
            user_id = _get_current_user_id()

            safe_name = secure_filename(filename)
            if not safe_name or safe_name != filename:
                return jsonify(success=False, message="Invalid filename"), 400

            doc = videos_collection.find_one({"user_id": user_id, "filename": filename, "sport": "football"})
            if not doc:
                return jsonify(success=False, message="Video not found"), 404

            return send_from_directory(app.config["UPLOAD_FOLDER"], filename, as_attachment=False)

        except ValueError as e:
            return jsonify(success=False, message=str(e)), 401
        except Exception:
            return jsonify(success=False, message="Failed to load video"), 500

    return app


if __name__ == "__main__":
    create_app().run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=True)

