import pika
import time
import json

def connect_to_rabbitmq():
    while True:
        try:
            print(" [*] Attempting to connect to RabbitMQ...")
            connection = pika.BlockingConnection(
                pika.ConnectionParameters(host='rabbitmq')
            )
            return connection
        except pika.exceptions.AMQPConnectionError:
            print(" [!] RabbitMQ not ready yet. Retrying in 2 seconds...")
            time.sleep(2)

def callback(ch, method, properties, body):
    user = json.loads(body)
    print(f" [x] Notification Service: Sending Welcome Email to {user['email']}...")
    time.sleep(1) 
    print(f" [x] Done!")
    ch.basic_ack(delivery_tag=method.delivery_tag)

connection = connect_to_rabbitmq()
channel = connection.channel()

channel.queue_declare(queue='user_notifications')
channel.basic_consume(queue='user_notifications', on_message_callback=callback, auto_ack=False)

print(' [*] Successfully connected! Waiting for messages. To exit press CTRL+C')
channel.start_consuming()