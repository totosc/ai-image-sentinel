# หากระบบมีผู้ใช้งานเพิ่มขึ้นเป็น 10,000 คนต่อนาที คุณจะปรับปรุง Architecture นี้อย่างไร?

1. แยก Storage ออกจาก container volume - ใช้ S3 แทน local volume เพื่อ scale worker ได้
2. Queue ที่รองรับ throughput สูง - Redis Streams หรือ RabbitMQ/Kafka + DLQ แทน
3. Autoscale Worker - เพิ่ม replica ตาม queue depth ด้วย tools เช่น Kubernetes
4. API Scale + Load Balancer - API stateless, scale หลาย instance หลัง LB
5. เปลี่ยนจาก polling → เปลี่ยนเป็น WebSocket/pubsub
6. เพิ่ม Observability ดู queue length, task duration, error rate , tracing/logging
7. เพิ่ม การเก็บข้อมูลประวัติใน DB
