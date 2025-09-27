# importing necessary libraries to build the smart blog post generator api
import os
from fastapi import FastAPI, HTTPException, BackgroundTasks
from typing import Dict, List, Optional
from pydantic import BaseModel
import google.generativeai as genai
from dotenv import load_dotenv
from enum import Enum

# ----Application Setup----

# load environment variables from the .env file
load_dotenv()

# Configure the gen ai client for generating blog posts
genai.configure(api_key = os.getenv("GOOGLE_API_KEY"))

# Initializing the FastAPI application
app = FastAPI()

#----In Memory Database----

# Dictionary with post_id as the key and blogpost object as the value
posts_db: Dict[int, 'BlogPost'] = {}
post_id_counter = 0

#----Pydantic Models----

# String Enums to track blog post status
class PostStatus(str, Enum):
    GENERATING = "generating"
    COMPLETE = "complete"
    UPDATING = "updating"
    FAILED = "failed"

# BlogPost input to be given by user
class BlogPostCreate(BaseModel):
    topic: str

# BlogPost input for the database record
class BlogPost(BaseModel):
    id: int
    topic: str
    status: PostStatus
    content: Optional[str] = None

# BlogPost update as per user specific instructions
class BlogPostUpdate(BaseModel):
    instructions: str

# Time taking BlogPost generation step using Gemini LLM, handled through Background Tasks
def generate_blog_post_content(post_id: int, topic: str, instructions: Optional[str] = None):

    """A slow function that hits Gemini LLM API to create blog post content.
       This will run in the background"""

    print (f"Generating the BlogPost content with {post_id} for the topic {topic}....")
    # Initializing the Gemini Client
    model = genai.GenerativeModel(
    model_name = "gemini-2.5-flash-lite",
    generation_config = {
        "temperature":0.7,
        "top_k":1,
        "top_p":1,
        "max_output_tokens":2048
    }
    )
    try:
        if instructions is None:
            # Prompt to send out to the LLM to create a blog post
            prompt = f"""You are an expert in creating clear and crisp blogposts. Create the blogpost for the following-: {topic}"""

        else:
            # Prompt to send out to the LLM to create a blog post with specific instructions
            prompt = f"""You are an expert in creating clear and crisp blogposts. 
            Create the blogpost for the following topic-: {topic}.
            You must follow the given specific instructions while creating it-: {instructions} """
        
        response = model.generate_content(prompt)
        content = response.text

        # Updating the in-memory DB for the generated BlogPost content
        posts_db[post_id].content = content
        posts_db[post_id].status = PostStatus.COMPLETE

        print(f"BlogPost generation is completed for postid {post_id} and topic {topic}")
        
    except Exception as e:
            posts_db[post_id].content = "Sorry, due to some technical difficulties, we are unable to create your blogposts. Please try again after some time."
            posts_db[post_id].status = PostStatus.FAILED
            print(f"BlogPost generation has failed for postid {post_id} and topic {topic} with the error {e}")

# ----API Endpoints----

# PostAPI call
@app.post('/posts', response_model = BlogPost, status_code = 202)
async def create_posts(posts_create: BlogPostCreate, background_tasks: BackgroundTasks):
    """To create a post as per the topic provided by the user"""

    # Refering to the global variable
    global post_id_counter
    post_id_counter += 1

    new_post = BlogPost(
        id = post_id_counter,
        topic = posts_create.topic,
        status = PostStatus.GENERATING
    )

    posts_db[post_id_counter] = new_post

    # Add the time-consuming AI blog generation function to the background tasks
    background_tasks.add_task(
        generate_blog_post_content, post_id_counter, posts_create.topic
    )

    # Immeadiately return the post object with content to the user
    return new_post

# GetAPI call
@app.get('/posts', response_model = List[BlogPost])
def retrieve_all_posts():
    """To retrieve all the posts available in database"""

    return list(posts_db.values())

# GetAPI call
@app.get('/posts/{post_id}', response_model = BlogPost)
def retrieve_specific_post(post_id: int):
    """To retrieve a specific post provided by a specific post id provided by the user"""

    retrieve_specific_post = posts_db.get(post_id, None)

    if retrieve_specific_post is None:
        error_detail = f"Post for the {post_id} id was not found"
        raise HTTPException(status_code = 404, detail = error_detail)
    
    return retrieve_specific_post

# DeleteAPI call
@app.delete('/posts/{post_id}')
def delete_specific_post(post_id: int):
    """To delete a specific post based on the post id provided by the user"""

    post_to_be_deleted = posts_db.get(post_id, None)
    id_post_to_be_deleted = post_to_be_deleted.id
    topic_post_to_be_deleted = post_to_be_deleted.topic

    is_post_deleted = posts_db.pop(post_id, None)

    if is_post_deleted is None:
        error_detail = f"Post for the {post_id} was not found"
        raise HTTPException(status_code=404, detail = error_detail)
    
    deleted_message = f"""The post with the id {id_post_to_be_deleted} and topic {topic_post_to_be_deleted} is successfully deleted from the database."""
    return deleted_message

# PUT API call
@app.put('/posts/{post_id}', response_model=BlogPost, status_code=202)
def update_posts(post_id: int, guidelines: BlogPostUpdate, background_tasks: BackgroundTasks):
    """If the user does not like the blog generated on the 1st attempt by the LLM then the user can provide that blog's post_id, along with instructions of what he wants in the blog post to get the desired blog post"""

    post_to_be_updated = posts_db.get(post_id, None)

    if post_to_be_updated is None:
        error_detail = f"Post for the {post_id} id was not found"
        raise HTTPException(status_code = 404, detail = error_detail)

    post_to_be_updated.status = PostStatus.UPDATING
    background_tasks.add_task(generate_blog_post_content, post_to_be_updated.id, post_to_be_updated.topic, guidelines.instructions)

    return post_to_be_updated