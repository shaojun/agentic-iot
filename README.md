# introduction
I have several iot device hardware products, i want to make them(all are embded device with system and software) expose api to cloud(call it as "Device API"), and allow customers to call these APIs to better use their devices, and also allow third party developers to build applications based on these APIs.

also, from commercial perspective, each call for these APIs can be a source of revenue, so the system need track the usage of these APIs, and do billing based on the usage.

# Module design

## iot hub
it's a standardalone http webapi service for manage products and devices, this service is a foundation for the whole system, and is not supposed to be exposed to customers, it's mainly for internal monitoring and use.
### product management
the product here means the device product, which is a category of devices, for example, "digital frame", "smart speaker", "smart display", etc, each product has the same group of "Device API", each product can have multiple devices, and each device has a unique device id.

#### product api definition
each device product has a fixed set of its api, which includes the api name, parameters(with detail schema) and descriptions, the definition here will be followed/aligned and implemented by the device side software.
api should has 2 types, one is `rpc`, which means the api will be called by external and a response is guranteed to be returned to caller. the other is `event`, which means the api will be triggered by the device itself, for example, when the device detect some events, it can trigger the event api to notify the external system.
we should use JSON RPC 2.0 as the standard for the rpc api, and use a standard format for the event api as well, this will make it easier for the external system to call and handle these APIs.

the definition of api should support admin user upload a json file to create/update the api definition for each product, and also support admin user to edit the api definition online via a form, this will make it easier for admin to manage the api definition.

> for this stage, let's focus on my product of `digital frame v1`, and pls create a default set of api for this product, for example:

rpc api:
* show_image - parameters can accept the image http url or base64 data, also the background music is optional as well, the return can be the status of the operation.
* play_video - parameters can accept the video http url or base64 data, the return can be the status of the operation.
* show_series_of_images - parameters can accept a list of image http url or base64 data, also the background music is optional as well, and interval between each image, the return can be the status of the operation.
* set_brightness - parameters can accept the brightness level, the return can be the status of the operation.
* search_content - parameters can accept the content keyword, the device will search the content based on the keyword and return the search result.

event api:
* on_status_change - the device can report its status actively periodically, msg body should contains fields of `name`,`value`,`datetime`,`description`,`previous_value` is optional.

### device management
each device has a unique device id, and a product id.
a tagging system should be supported for the devices, admin can set different tags for each device, or bulk set tags for multiple devices, and then these tags can be used for device management, for example, admin can filter the devices based on the tags, or send rpc api call to a group of devices with specific tag.

#### device registration and api comm setup
when device is online, it will register itself to the iot hub with its device id and product id, and other information via http request, and then the iot hub returns the mqtt broker address and topic for this device, then the device can use mqtt protocol to subscribe/pub the topic for receiving the rpc api calls and response, also can publish to the topic for the event api.

we defaultly use mqtt broker: `ai.vistipark.cn` with port `1883`, mqtt client id is the device id, name and pwd are all `device_id`. the topic for receive rpc api call should like: `thing/down/rpc/{rpc_api_name}/{product_id}/{device_id}`, the topic for publish rpc api response should like: `thing/up/rpc/{rpc_api_name}/{product_id}/{device_id}`, the topic for publish event api should like: `thing/up/event/{event_api_name}/{product_id}/{device_id}`.

#### devices view and management
the iot hub should provide a view for all devices, and also the detail view for each device, in the detail view, it should show the device profile(online/offline records), and also the api definition of the device, and also the usage history of the device, this will help admin to monitor the devices.

and a online test tool for the rpc api should be provided as well, admin can select the api and parameters, and then send the request to the device, and then show the response from the device, this will help admin to test the api and also monitor the device.

### user management
the iot hub mainly used by the internal staff, so here we can build a simple user management system, a superadmin can create other users, and assign them to only operate on products with specific tags, for example, user A can only operate on the devices with tag "area:china", user B can only operate on the devices with tag "release:v1", and so on, this will help to control the access of the devices and also make the management easier.

the superadmin defaultly use username/pwd of `admin/admin`, and other users can be created by the superadmin.

### http api for external system
the iot hub should provide a set of http api for the external system to call the device api, for example, the external system can call the http api of iot hub to call the rpc api of the device, and also can receive the event api from the device via the websocket connection with the iot hub, this will make it easier for the external system to integrate with the devices.


## feature store
from the business model perspective, i want introduce a service of "feature store", it's a standardalone http webapi service which the interface with external applications(web app/mobile app/agent app) to operate device.

on downwards perspective, it connects with `iot hub` web service to get all Device API and product info.
on upwards perspective, it opens a set of http api for external applications to call, and these api are called "features", each feature could be a directly raw "DEVICE API", also could be a combination of one or more Device API even mixed with other external services, for example, a feature can be "show a series of images with background music", which can call the Device API of `show_series_of_images` with the parameters of image list and background music, another feature can be "turn image to cartoon style and show on device", which can call an external image processing service to process the image, and then call the Device API of `show_image` to show the processed image on device, so as long as the Device API is there in the iot hub, we can create various features based on these Device API, and then publish these features in the "feature store" for external applications to call, this will make it easier for the external applications to operate the devices, and also increase the value of the devices.

### features management

let's defaulty expose all Device API as features in the feature store at the beginning, and also allows to create extended features, these extended features is defined with a http api as well, could be pointing to any url, as long as it can be called by feature store service, and the feature store will call the extended feature api when the feature is called by external applications, this will make it easier for us to create new features without changing the code of feature store service, and also make it easier for third party developers to create new features based on the Device API.

a feature should target a specific product, and also can have tags for better management, for example, a feature can target the product of "digital frame", and has tags of "image processing", "video processing", etc, this will make it easier for external applications to discover the features based on the product and tags.

so there are several roles in the feature store feature:
the super admin - can create/update/delete any feature, and also manage the users.
the feature user - the customers who can call the features, they can only see the features which are published and also have the access permission, they can call the features but cannot create/update/delete any feature, feature store actually didn't define the concept of "customer" as a role, when a calling request comes in, the feature store will check the access permission via a external auth service(another http web api endpoint, it takes the responsible for authentication, should return a boolean indicating whether the customer is valid, and username/device/product info this user has access to), and for now this external verification can be optionally disable for better debug, so the requeest must carry username/product/device info, if the request is from a valid customer, then the feature store will treat it as a "feature user" and allow it to call the features which are published and also have the access permission, otherwise, the feature store will reject the request.
the feature developer - the third party developers who can create new features by calling the extended feature api, they can only create/update/delete the features on the product they are assigned to, and also can call the features but cannot manage the users.

### charging and billing
as mentioned before, each call for the features can be a source of revenue, so we need to track the usage of the features, and do billing based on the usage.
so let's bring in a points system for the billing, each feature can have a points cost, for example, the feature of "show a series of images with background music" can cost 10 points for each call, and the feature of "turn image to cartoon style and show on device" can cost 20 points for each call, and so on, the customers can buy points in advance, and then use these points to call the features, this will make it easier for us to do the billing and also make it easier for customers to understand the cost of using the features.





## agent app
the agent app is a intelligent assistant that can help customers to operate their devices in a more natural way, for example, the customer can ask the agent to "show me some beautiful images on my digital frame", and then the agent can understand the customer's request, and then call the feature of "show a series of images with background music" with the parameters of image list and background music, and then show the images on the customer's digital frame, this will make it easier for customers to use their devices, and also increase the value of the devices.

it's a standalone application, it can be a web app or a mobile app, and it connects with the feature store service to get all the features info, and also call the features to operate the devices, and also can receive the event api from the devices via the websocket connection with the iot hub, this will make it easier for the agent to integrate with the devices.

# sample code
## agent

### using openai-agent-sdk
```

import asyncio
import os
from typing import Annotated

from dotenv import load_dotenv
from openai import AsyncOpenAI
from agents import Agent, FileSearchTool, OpenAIChatCompletionsModel, Runner, ShellTool, WebSearchTool, function_tool, set_tracing_disabled
from agents.stream_events import RawResponsesStreamEvent
from openai.types.responses import ResponseTextDeltaEvent

# as we don't use openai models, so disable the tracing to avoid unnecessary logs
set_tracing_disabled(disabled=True)
load_dotenv()

base_url = os.environ["OPENAI_BASE_URL"]
api_key = os.environ["DASHSCOPE_API_KEY"]
model_name = os.getenv("MODEL", "qwen-plus")

client = AsyncOpenAI(base_url=base_url, api_key=api_key)


@function_tool()
def query_device_features(
    product_id: Annotated[str, "The device product ID to look up."],
    device_id: Annotated[str, "The device ID to look up."],
) -> list[str]:
    """
    query_device_features is a function tool that allows you to query the metadata of a device based on its product ID and device ID. It returns a list of available API names that can be called for the specified device.
    Args:
    - product_id: The device product ID to look up.
    - device_id: The device ID to look up.
    Returns:    A list of available API names its spec details include parameters(with detail schema) and descriptions.
    """
    pass
    
@function_tool()
def call_device_features(
    product_id: Annotated[str, "The device product ID to look up."],
    device_id: Annotated[str, "The device ID to look up."],
    api_name: Annotated[str, "The API name to call."],
    params: Annotated[dict, "The parameters to call the API with."],
) -> dict:
    """
    call_device_features is a function tool that allows you to call a specific API for a device based on its product ID, device ID, and API name. It returns the result of the API call.
    """
    pass

agent = Agent(
    name="Aliyun Assistant",
    instructions="You are a helpful assistant that can query and call device features to help users understand their IoT devices better.",
    tools=[
        query_device_features,
        call_device_features,
    ],
    model=OpenAIChatCompletionsModel(model=model_name, openai_client=client),
)


async def main() -> None:
    result = Runner.run_streamed(agent, input="Tell me about the profile of customer 123 and search the web for the latest news on AI.")
    async for event in result.stream_events():
        print(f"Received event: {event}")
        if isinstance(event, RawResponsesStreamEvent):
            data = event.data
            if isinstance(data, ResponseTextDeltaEvent) and data.delta:
                print(data.delta, end="", flush=True)

    print()


if __name__ == "__main__":
    asyncio.run(main())
```