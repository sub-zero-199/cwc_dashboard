import cv2
cap = cv2.VideoCapture("rtsp://admin:Admin123@192.168.1.168:554/streaming?channel=01&subtype=B")
while cap.isOpened():
    ret, frame = cap.read()
    if ret:
        # Process frame (e.g., YOLO inference)
        cv2.imshow('Stream', frame)
    if cv2.waitKey(1) & 0xFF == ord('q'):
        break
cap.release()
cv2.destroyAllWindows()
