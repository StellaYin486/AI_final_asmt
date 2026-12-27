"""A preview never invokes the detector without a current request."""
import cv2


def process_frame(server, detector, bgr, captured):
    if not server.accepts_frame(captured):
        return cv2.flip(bgr, 1), [], None
    frame, hands, ms = detector.detect(bgr)
    # observe also checks the timestamp against the current request. An in-flight
    # detection finishing after a cancellation cannot confirm the following round.
    server.observe(bool(hands), captured)
    return frame, hands, ms
