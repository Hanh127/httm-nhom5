"""Quick CLI test for SmartParkingALPR on an image file or webcam."""

from __future__ import annotations

import argparse
import cv2

from nhan_dien_bien_so import SmartParkingALPR, draw_annotations


def main() -> None:
    parser = argparse.ArgumentParser(description="Test Car/Truck + VN License Plate AI")
    parser.add_argument("--image", type=str, help="Path to test image")
    parser.add_argument("--camera", type=int, default=0, help="Webcam index if --image not set")
    args = parser.parse_args()

    alpr = SmartParkingALPR()

    if args.image:
        frame = cv2.imread(args.image)
        if frame is None:
            raise FileNotFoundError(f"Cannot read image: {args.image}")
        res = alpr.process_frame(frame)
        print(f"Loại xe : {res.vehicle_label} ({res.vehicle_type}, conf={res.vehicle_conf:.2f})")
        print(f"Biển số : {res.plate_number} (raw='{res.plate_raw}', conf={res.plate_conf:.2f})")
        cv2.imshow("ALPR Result", draw_annotations(frame, res))
        cv2.waitKey(0)
        cv2.destroyAllWindows()
        return

    cap = cv2.VideoCapture(args.camera)
    print("Press 'q' to quit.")
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        res = alpr.process_frame(frame)
        vis = draw_annotations(frame, res)
        cv2.imshow("ALPR Live", vis)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break
    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
